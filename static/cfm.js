/* Karvaan v7 - Classic style screens and look.
   Loaded after the ERP's own script (static/app.html). It reads the old API and the read-only /api/cfm/* routes.
   New entries, edits and deletes are sent to the old routes, so approvals, lock date and every check stay the same.
   "Classic look" in the bottom bar switches this layer off (old screens come back). */
(function () {
'use strict';
var W = window, D = document;
if (typeof W.SCREENS !== 'object' || typeof W.api !== 'function' || typeof W.go !== 'function') return;
var CF = W.CF = {v: '7.0', orig: {}, st: {}, on: true, title: '', cur: ['dash', '']};
CF.on = true; /* v8: the Classic look is the only look (the classic switch is removed) */ try { W.localStorage.removeItem('cfm_look'); } catch (e) {}

/* ================= helpers ================= */
function $(i) { return D.getElementById(i); }
function esc(s) { return String(s == null ? '' : s).replace(/[&<>"']/g, function (c) { return {'&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;'}[c]; }); }
function num(n) { n = +n || 0; return n.toLocaleString('en-US', {minimumFractionDigits: 0, maximumFractionDigits: 2}); }
function rs(n) { return 'Rs. ' + num(n); }
function dash(n) { return (+n) ? num(n) : '&ndash;'; }
function drcr(n) { n = Math.round((+n || 0) * 100) / 100; return n === 0 ? '0' : num(Math.abs(n)) + (n > 0 ? ' Dr' : ' Cr'); }
function pad(n) { return ('0' + n).slice(-2); }
function iso(d) { return d.getFullYear() + '-' + pad(d.getMonth() + 1) + '-' + pad(d.getDate()); }
function today() { return iso(W.pkNow ? W.pkNow() : new Date()); }   // v15h: Pakistan date even if this PC's clock zone is wrong
function mstart() { return today().slice(0, 8) + '01'; }
function isoOk(s) { return /^\d{4}-\d{2}-\d{2}$/.test(String(s || '')); }
function dmy(s) { s = String(s || ''); return /^\d{4}-\d{2}-\d{2}/.test(s) ? s.slice(8, 10) + '/' + s.slice(5, 7) + '/' + s.slice(2, 4) : s; }
function dmY(s) { s = String(s || ''); return /^\d{4}-\d{2}-\d{2}/.test(s) ? s.slice(8, 10) + '-' + s.slice(5, 7) + '-' + s.slice(0, 4) : s; }
function can(p) { try { return typeof W.can === 'function' ? !!W.can(p) : true; } catch (e) { return false; } }
function me() { return W.ME || {}; }
function company() { return me().company || 'My Company'; }
function initials() { var w = company().split(/\s+/).filter(Boolean); return (w.length > 1 ? w.slice(0, 3).map(function (x) { return x[0]; }).join('.') : company().slice(0, 3)).toUpperCase(); }
function main() { return $('main'); }
function enc(s) { return encodeURIComponent(s == null ? '' : s); }
function low(s) { return String(s == null ? '' : s).toLowerCase(); }
function sum(a, f) { return Math.round(a.reduce(function (t, r) { return t + (+f(r) || 0); }, 0) * 100) / 100; }
function onEnter(ids, fn) { ids.forEach(function (i) { var e = $(i); if (e) e.addEventListener('keydown', function (ev) { if (ev.key === 'Enter' && !$('cf-pl')) { ev.preventDefault(); fn(); } }); }); }

var ICO = {
  wallet: 'M3 7h15a3 3 0 013 3v7a3 3 0 01-3 3H5a2 2 0 01-2-2V7zM3 7l12-4 2 4M16 14h2',
  book: 'M4 4h6a3 3 0 013 3v13a2 2 0 00-2-2H4zM20 4h-6a3 3 0 00-3 3v13a2 2 0 012-2h7z',
  plus: 'M12 5v14M5 12h14', minus: 'M5 12h14',
  truck: 'M3 6h11v9H3zM14 9h4l3 3v3h-7M7 18a2 2 0 100-4 2 2 0 000 4zM17 18a2 2 0 100-4 2 2 0 000 4z',
  list: 'M8 6h13M8 12h13M8 18h13M3 6h.01M3 12h.01M3 18h.01',
  filter: 'M3 5h18l-7 8v6l-4 2v-8z', file: 'M6 2h9l5 5v15H6zM14 2v6h6',
  print: 'M6 9V3h12v6M6 18H4v-7h16v7h-2M8 14h8v7H8z',
  eye: 'M2 12s4-7 10-7 10 7 10 7-4 7-10 7S2 12 2 12zM12 15a3 3 0 100-6 3 3 0 000 6z',
  edit: 'M4 20h4L19 9l-4-4L4 16zM14 6l4 4', trash: 'M4 7h16M10 11v6M14 11v6M6 7l1 13h10l1-13M9 7V4h6v3',
  search: 'M11 18a7 7 0 100-14 7 7 0 000 14zM21 21l-5-5', refresh: 'M20 12a8 8 0 11-2.3-5.7M20 4v5h-5',
  user: 'M12 12a4 4 0 100-8 4 4 0 000 8zM4 21a8 8 0 0116 0', logout: 'M15 4h4v16h-4M10 8l-4 4 4 4M6 12h11',
  clock: 'M12 21a9 9 0 100-18 9 9 0 000 18zM12 7v5l3 2', check: 'M5 12l5 5L20 7',
  chart: 'M4 20V4M4 20h16M8 16v-5M12 16V8M16 16v-3', up: 'M12 19V5M5 12l7-7 7 7', down: 'M12 5v14M5 12l7 7 7-7',
  coins: 'M12 7c4 0 7-1 7-2.5S16 2 12 2 5 3 5 4.5 8 7 12 7zM5 4.5v6c0 1.4 3 2.5 7 2.5s7-1.1 7-2.5v-6M5 10.5v6c0 1.4 3 2.5 7 2.5s7-1.1 7-2.5v-6',
  layers: 'M12 3l9 5-9 5-9-5zM3 13l9 5 9-5', box: 'M3 7l9-4 9 4-9 4zM3 7v10l9 4 9-4V7M12 11v10',
  cart: 'M3 4h2l2 11h11l2-8H7M9 20a1 1 0 100-2 1 1 0 000 2zM17 20a1 1 0 100-2 1 1 0 000 2z',
  bag: 'M5 8h14l-1 13H6zM9 8V6a3 3 0 016 0v2', monitor: 'M3 4h18v12H3zM8 20h8M12 16v4',
  receipt: 'M6 2h12v20l-3-2-3 2-3-2-3 2zM9 7h6M9 11h6M9 15h4', scale: 'M12 3v18M5 7h14M7 7l-3 7h6zM17 7l-3 7h6z',
  users: 'M9 11a4 4 0 100-8 4 4 0 000 8zM2 21a7 7 0 0114 0M17 11a3 3 0 100-6M22 21a6 6 0 00-5-6',
  expand: 'M4 9V4h5M20 9V4h-5M4 15v5h5M20 15v5h-5', alert: 'M12 3l10 18H2zM12 10v5M12 18h.01',
  calc: 'M5 3h14v18H5zM8 7h8M8 12h2M12 12h2M16 12h0M8 16h2M12 16h2',
  x: 'M6 6l12 12M18 6L6 18'
};
function ic(k, s) { s = s || 16; return '<svg viewBox="0 0 24 24" width="' + s + '" height="' + s + '" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="' + (ICO[k] || '') + '"/></svg>'; }

/* ================= API status (Processing / Connected) ================= */
var BUSY = 0, ONLINE = true, _api = W.api;
W.api = function () {
  BUSY++; sb();
  return _api.apply(this, arguments).then(function (r) { BUSY = Math.max(0, BUSY - 1); ONLINE = true; sb(); return r; },
    function (e) { BUSY = Math.max(0, BUSY - 1); if (e && /failed to fetch|networkerror|load failed/i.test(e.message || '')) ONLINE = false; sb(); throw e; });
};
function get(url) { return W.api('GET', url); }
function send(url, body) { return W.api('POST', url, body || {}); }

/* ================= small UI parts ================= */
function toast(t, kind) {
  var el = $('cf-toast'); if (!el) { el = D.createElement('div'); el.id = 'cf-toast'; el.setAttribute('role', 'status'); D.body.appendChild(el); }
  el.className = kind || ''; el.textContent = t; el.hidden = false; clearTimeout(toast.t); toast.t = setTimeout(function () { el.hidden = true; }, 5000);
}
var PROC = {on: false, t: 0, step: 0, iv: 0};
var STEPS = ['Loading module', 'Loading tables', 'Sorting and indexing', 'Showing records', 'Complete'];
function procOpen() {
  PROC.on = true; PROC.step = 0; clearTimeout(PROC.t);
  PROC.t = setTimeout(function () {
    if (!PROC.on || $('cf-proc')) return;
    var o = D.createElement('div'); o.id = 'cf-proc';
    o.innerHTML = '<div class="bx"><div class="k">Processing</div><div class="h" id="cf-ph">Loading</div><div class="s">Please wait, the data is being read.</div><ul id="cf-pl2"></ul><div class="bar"><b id="cf-pb"></b></div></div>';
    D.body.appendChild(o); procDraw();
    PROC.iv = setInterval(function () { if (PROC.step < 3) { PROC.step++; procDraw(); } }, 420);
  }, 350);
}
function procDraw() {
  var ul = $('cf-pl2'); if (!ul) return;
  ul.innerHTML = STEPS.map(function (s, i) { return '<li class="' + (i < PROC.step ? 'd' : i === PROC.step ? 'a' : '') + '"><i></i>' + s + '</li>'; }).join('');
  $('cf-ph').textContent = STEPS[PROC.step]; $('cf-pb').style.width = ((PROC.step + 1) * 20) + '%';
}
function procClose() {
  PROC.on = false; clearTimeout(PROC.t); clearInterval(PROC.iv);
  var o = $('cf-proc'); if (!o) return; PROC.step = 4; procDraw(); setTimeout(function () { if (o.parentNode) o.remove(); }, 220);
}
async function busy(p) { procOpen(); try { return await p; } finally { procClose(); } }

function banner(title, icon, o) {
  o = o || {};
  return '<div class="cf-banner' + (o.left ? ' left' : '') + '"><div class="cf-bt">' + ic(icon, 21) + '<span>' + esc(title) + '</span></div><div class="cf-bx">' +
    (o.x === false ? '' : '<button class="cf-btn sm g" data-x="excel">' + ic('file', 14) + ' Excel</button><button class="cf-btn sm r" data-x="pdf">' + ic('file', 14) + ' PDF</button><button class="cf-btn sm k" data-x="print">' + ic('print', 14) + ' Print</button>') +
    (o.extra || '') + '</div></div>';
}
function cards(list) {
  return '<div class="cf-cards">' + list.map(function (c) {
    return '<div class="cf-card"><span class="ic ' + c.c + '">' + ic(c.i, 18) + '</span><div style="min-width:0"><div class="lb">' + esc(c.l) + '</div>' +
      (c.s !== undefined ? '<div class="sub" id="' + c.id + '_s">' + esc(c.s) + '</div>' : '') + '<div class="vl" id="' + c.id + '">' + (c.v || '&hellip;') + '</div></div></div>';
  }).join('') + '</div>';
}
function setv(id, v) { var e = $(id); if (e) e.innerHTML = v; }
function panel(title, icon, id, after) {
  return '<div class="cf-panel"><div class="cf-ph"><span class="t">' + ic(icon, 16) + ' ' + esc(title) + '</span><span id="' + id + '_n" class="cf-badge">&hellip;</span></div>' + (after || '') + '<div class="cf-tw" id="' + id + '"></div></div>';
}
function empty(t, s) { return '<div class="cf-empty">' + ic('chart', 34) + '<b>' + esc(t || 'Ready to generate') + '</b><span>' + esc(s || 'Set filters above and click Generate to load the report.') + '</span></div>'; }
function errHtml(e) { return '<div class="msg e" style="margin:12px">' + esc(e && e.message || e) + '</div>'; }
function stBadge(s) { var k = {Confirmed: 'ok', Posted: 'ok', posted: 'ok', Voided: 'void', void: 'void', Reversal: 'rev', Pending: 'pend'}[s] || 'ok'; return '<span class="cf-st ' + k + '">' + esc(s === 'posted' ? 'Confirmed' : s === 'void' ? 'Deleted' : s) + '</span>'; }
function abtn(act, id, cls, icon, label, extra) { return '<button class="cf-btn xs ' + cls + '" data-act="' + act + '" data-id="' + id + '"' + (extra || '') + ' title="' + esc(label) + '">' + ic(icon, 13) + ' ' + esc(label) + '</button>'; }
function hy(t) { return '<span class="cf-hy">' + esc(t || '-') + '</span>'; }

function csvDownload(name, rows) {
  var t = rows.map(function (r) { return r.map(function (v) { v = v == null ? '' : String(v); return /[",\r\n]/.test(v) ? '"' + v.replace(/"/g, '""') + '"' : v; }).join(','); }).join('\r\n');
  var a = D.createElement('a'); a.href = URL.createObjectURL(new Blob(['' + t], {type: 'text/csv;charset=utf-8'})); a.download = name;
  D.body.appendChild(a); a.click(); setTimeout(function () { URL.revokeObjectURL(a.href); a.remove(); }, 800);
}
/* v18y5 (05-12-2026, Manesh): "Show / Print" (and Print / PDF) now opens the report full page in a new tab, and the
   printing is asked there. The new tab shows what the printer would get (the screen's print styles), with Print and
   Close on top. If the browser blocks the new tab, it prints here as before. */
function rvAttr(s) { return String(s || '').replace(/&/g, '&amp;').replace(/"/g, '&quot;').replace(/</g, '&lt;'); }
function rvCss() {
  var links = '', out = '';
  [].forEach.call(D.styleSheets, function (ss) {
    var rules = null;
    try { rules = ss.cssRules; } catch (e) { rules = null; }
    if (!rules) { if (ss.href) links += '<link rel="stylesheet" href="' + rvAttr(ss.href) + '">'; return; }
    [].forEach.call(rules, function (r) {
      if (r.media && r.cssRules && /print/i.test(r.media.mediaText || '')) {
        [].forEach.call(r.cssRules, function (x) { out += x.cssText + '\n'; });   /* the print look, on the screen too */
      } else out += r.cssText + '\n';
    });
  });
  return links + '<style>' + out.replace(/<\/style/gi, '<\\/style') + '</style>';
}
function viewTab(k) {
  var src = D.querySelector('main'), w = null;
  if (!src) return false;
  try { w = W.open('', '_blank'); } catch (e) { w = null; }
  if (!w) return false;
  try {
    var c = src.cloneNode(true), cv = src.querySelectorAll('canvas');
    [].forEach.call(c.querySelectorAll('canvas'), function (n, i) {
      try { var im = D.createElement('img'); im.src = cv[i].toDataURL('image/png'); im.style.maxWidth = '100%'; n.parentNode.replaceChild(im, n); } catch (e) {}
    });
    [].forEach.call(c.querySelectorAll('script, button'), function (n) { n.parentNode.removeChild(n); });   /* the screen's own buttons do nothing there */
    var title = rvAttr(D.title || 'Report');
    var html = '<!doctype html><html><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">' +
      '<title>' + title + '</title><base href="' + rvAttr(location.origin) + '/">' + rvCss() +
      '<style>html,body{background:#fff!important}body{margin:0}main{padding:0!important}' +
      '.rv-bar{position:sticky;top:0;z-index:999;display:flex;gap:8px;align-items:center;padding:8px 16px;background:#0f172a;color:#fff;font:600 13px/1.3 system-ui,-apple-system,"Segoe UI",sans-serif}' +
      '.rv-bar button{font:inherit;padding:7px 18px;border-radius:6px;border:0;cursor:pointer}' +
      '.rv-bar .rv-p{background:#facc15;color:#111}.rv-bar .rv-c{background:#334155;color:#fff}' +
      '.rv-bar span{margin-left:auto;opacity:.8;font-weight:500}.rv-page{padding:14px 18px}' +
      '@media print{.rv-bar{display:none!important}.rv-page{padding:0}}</style></head>' +
      '<body class="' + rvAttr(D.body.className) + '"><div class="rv-bar">' +
      '<button type="button" class="rv-p" onclick="window.print()">Print</button>' +
      '<button type="button" class="rv-c" onclick="window.close()">Close</button>' +
      '<span>For PDF, choose "Save as PDF" as the printer.</span></div>' +
      '<div class="rv-page">' + c.outerHTML + '</div></body></html>';
    w.document.open(); w.document.write(html); w.document.close();
    if (k === 'pdf') setTimeout(function () { try { w.focus(); w.print(); } catch (e) {} }, 800);
    return true;
  } catch (e) {
    try { w.close(); } catch (x) {}
    return false;
  }
}
D.addEventListener('click', function (e) {   /* the older report screens: their Print button / link also opens the new tab */
  var b = e.target && e.target.closest ? e.target.closest('[onclick]') : null;
  if (!b || !/^\s*window\.print\(\)\s*;?\s*$/.test(b.getAttribute('onclick') || '')) return;
  if (/label/i.test(b.textContent || '') || !b.closest('main')) return;
  if (viewTab('print')) { e.preventDefault(); e.stopPropagation(); }
}, true);

function wireX(root, getCsv) {
  root.querySelectorAll('[data-x]').forEach(function (b) {
    b.onclick = function () {
      var k = b.getAttribute('data-x');
      if (k === 'excel') { var c = getCsv && getCsv(); if (!c || !c.rows || c.rows.length < 2) { toast('Generate the report first, then export.'); return; } csvDownload(c.name, c.rows); return; }
      if (viewTab(k)) return;                             // v18y5: the report opens full page in a new tab; printing is asked there
      if (k === 'pdf') toast('In the print window choose "Save as PDF" as the printer.');
      setTimeout(function () { W.print(); }, k === 'pdf' ? 500 : 0);
    };
  });
}

/* modal and confirm */
function modal(title, body, foot, wide, outsideCloses) {
  closeModal();
  var m = D.createElement('div'); m.className = 'cf-modal'; m.id = 'cf-modal';
  m.innerHTML = '<div class="cf-mbox' + (wide ? ' wide' : '') + '" role="dialog" aria-modal="true" aria-label="' + esc(title) + '"><div class="cf-mh"><b>' + esc(title) + '</b><button class="x" aria-label="Close" data-close>&times;</button></div><div class="cf-mb">' + body + '</div>' + (foot ? '<div class="cf-mf">' + foot + '</div>' : '') + '</div>';
  D.body.appendChild(m);
  m.querySelectorAll('[data-close]').forEach(function (b) { b.addEventListener('click', closeModal); });
  if (outsideCloses) m.addEventListener('mousedown', function (e) { if (e.target === m) closeModal(); });
  return m;
}
function closeModal() { var m = $('cf-modal'); if (m) m.remove(); pkClose(); CF.ctrlD = null; }
function ask(title, text, ok, danger) {
  return new Promise(function (res) {
    modal(title, '<p style="margin:0;color:#cbd5e1;line-height:1.6">' + esc(text) + '</p>', '<button class="cf-btn ghostw" id="cf-an">Cancel</button><button class="cf-btn ' + (danger ? 'r' : 'y') + '" id="cf-ay">' + esc(ok) + '</button>', false, false);
    $('cf-ay').onclick = function () { closeModal(); res(true); };
    $('cf-an').onclick = function () { closeModal(); res(false); };
    $('cf-modal').querySelector('[data-close]').onclick = function () { closeModal(); res(false); };
    $('cf-ay').focus();
  });
}
function viewDoc(kind, id, title) {
  modal(title, '<iframe class="cf-frame" title="' + esc(title) + '" src="/print/' + kind + '/' + id + '"></iframe>',
    '<button class="cf-btn ghostw" data-close>Close</button><button class="cf-btn y" id="cf-vp">' + ic('print') + ' Print</button>', true, true);
  $('cf-vp').onclick = function () { W.open('/print/' + kind + '/' + id + '?print=1', '_blank'); };
}
function printDoc(kind, id) { W.open('/print/' + kind + '/' + id + '?print=1', '_blank'); }

/* ================= masters and account picker ================= */
var M = {acc: {}, code: {}, party: {}, pacc: {}};
async function masters(force) {
  if (typeof W.loadMasters === 'function' && (force || !(W.ACCS && W.ACCS.length))) await W.loadMasters();
  else if (typeof W.loadMasters === 'function' && force !== false) await W.loadMasters();
  M.acc = {}; M.code = {}; M.party = {}; M.pacc = {};
  (W.ACCS || []).forEach(function (a) { M.acc[a.id] = a; M.code[a.code] = a; });
  (W.PARTS || []).forEach(function (p) { M.party[p.id] = p; if (p.account_id) M.pacc[p.account_id] = p; });
}
function headOf(a) { if (!a) return null; return M.acc[a.parent_id] || (a.is_group ? a : null); }
function isCash(a) { return a && !a.is_group && a.type === 'asset' && (a.code === '1100' || /^12\d\d$/.test(a.code)); }
function cashAccs() { return (W.ACCS || []).filter(isCash); }
function objOfLine(l) {
  if (l.party_id) return {t: 'p', id: l.party_id, aid: l.account_id, name: l.name};
  return {t: 'a', id: l.account_id, aid: l.account_id, name: l.name};
}
function pickList(o) {
  var out = [];
  (W.PARTS || []).forEach(function (p) {
    if (o.kinds && o.kinds.indexOf(p.kind) < 0) return;
    var a = M.acc[p.account_id] || {};
    out.push({t: 'p', id: p.id, aid: p.account_id, code: a.code || '', name: p.name, city: p.city || '', head: (headOf(a) || {}).name || p.kind,
      s: low(p.name + ' ' + (a.code || '') + ' ' + (p.city || '') + ' ' + p.kind)});
  });
  if (o.accounts !== false) (W.ACCS || []).forEach(function (a) {
    if (a.is_group || a.party_id || a.active === 0) return;
    if (o.noCash && isCash(a)) return;
    if (o.noCode && a.code === o.noCode) return;                 // v15s: the cash book itself (banks stay: cash deposited in a bank)
    out.push({t: 'a', id: a.id, aid: a.id, code: a.code, name: a.name, city: '', head: (headOf(a) || {}).name || a.type, s: low(a.name + ' ' + a.code + ' ' + a.type)});
  });
  return out;
}
function pkHtml(id, ph, v) { return '<div class="cf-pk">' + ic('search', 15) + '<input id="' + id + '" placeholder="' + esc(ph || 'Search by name, code or city...') + '" value="' + esc(v || '') + '"></div>'; }
function pkClose() { var pl = $('cf-pl'); if (pl) pl.remove(); }
function picker(inp, o) {
  if (!inp) return null;
  o = o || {}; var wrap = inp.parentNode, list = null, cur = [], hi = 0;
  inp.setAttribute('autocomplete', 'off'); inp.setAttribute('spellcheck', 'false');
  function render() {
    list = list || pickList(o);
    var words = low(inp.value).trim().split(/\s+/).filter(Boolean);
    cur = list.filter(function (x) { return words.every(function (w) { return x.s.indexOf(w) >= 0; }); }).slice(0, 80);
    var pl = $('cf-pl'); if (!pl) { pl = D.createElement('div'); pl.id = 'cf-pl'; pl.setAttribute('role', 'listbox'); D.body.appendChild(pl); }
    pl.dataset.owner = inp.id;
    var r = inp.getBoundingClientRect(), below = W.innerHeight - r.bottom;
    pl.style.left = Math.max(6, Math.min(r.left, W.innerWidth - Math.max(r.width, 330) - 6)) + 'px'; pl.style.width = Math.max(r.width, 330) + 'px';
    if (below < 230 && r.top > below) { pl.style.top = ''; pl.style.bottom = (W.innerHeight - r.top + 4) + 'px'; } else { pl.style.bottom = ''; pl.style.top = (r.bottom + 4) + 'px'; }
    hi = Math.max(0, Math.min(hi, cur.length - 1));
    pl.innerHTML = cur.length ? cur.map(function (x, i) {
      return '<div class="o' + (i === hi ? ' on' : '') + '" role="option" data-i="' + i + '"><span class="cf-code">' + esc(x.code || '---') + '</span><span class="nm">' + esc(x.name) + '</span><span class="rt"><b>' + esc(x.head) + '</b>' + (x.city ? '<br>' + esc(x.city) : '') + '</span></div>';
    }).join('') : '<div class="none">No account found</div>';
    pl.querySelectorAll('.o').forEach(function (el) { el.addEventListener('mousedown', function (e) { e.preventDefault(); pick(cur[+el.getAttribute('data-i')]); }); });
    var on = pl.querySelector('.o.on'); if (on && on.scrollIntoView) on.scrollIntoView({block: 'nearest'});
  }
  function pick(x) { if (!x) return; set(x); pkClose(); if (o.onPick) o.onPick(x); }
  function set(x) {
    if (!x) { inp.value = ''; delete inp.dataset.t; delete inp.dataset.id; delete inp.dataset.aid; wrap.classList.remove('sel'); return; }
    inp.value = x.name; inp.dataset.t = x.t; inp.dataset.id = x.id; inp.dataset.aid = x.aid || ''; wrap.classList.add('sel');
  }
  inp.addEventListener('focus', function () { if (!inp.dataset.id) { hi = 0; render(); } else inp.select(); });
  inp.addEventListener('input', function () { var had = !!inp.dataset.id; delete inp.dataset.t; delete inp.dataset.id; delete inp.dataset.aid; wrap.classList.remove('sel'); hi = 0; render(); if (had && o.onClear) o.onClear(); });
  inp.addEventListener('keydown', function (e) {
    var open = $('cf-pl') && $('cf-pl').dataset.owner === inp.id;
    if (e.key === 'ArrowDown') { e.preventDefault(); if (open) hi = Math.min(hi + 1, cur.length - 1); render(); }
    else if (e.key === 'ArrowUp') { e.preventDefault(); hi = Math.max(hi - 1, 0); render(); }
    else if (e.key === 'Enter' && open && cur[hi]) { e.preventDefault(); e.stopPropagation(); pick(cur[hi]); if (o.next) o.next(); }
    else if (e.key === 'Escape' && open) { e.stopPropagation(); pkClose(); }
    else if (e.key === 'Tab') pkClose();
  });
  inp.addEventListener('blur', function () { setTimeout(function () { var pl = $('cf-pl'); if (pl && pl.dataset.owner === inp.id) pkClose(); }, 160); });
  var api = {
    val: function () { return inp.dataset.id ? {t: inp.dataset.t, id: +inp.dataset.id, aid: +inp.dataset.aid || null, name: inp.value} : null; },
    set: set, el: inp
  };
  if (o.value) set(o.value);
  return api;
}

/* ================= shell: top menu, header, status bar ================= */
function fonts() {
  if ($('cf-font')) return;
  var l = D.createElement('link'); l.id = 'cf-font'; l.rel = 'stylesheet';
  l.href = 'https://fonts.googleapis.com/css2?family=Plus+Jakarta+Sans:wght@400;500;600;700;800&display=swap'; D.head.appendChild(l);
}
function coName() { var w = company().toUpperCase().split(/\s+/); return '<em>' + esc(w[0]) + '</em> ' + esc(w.slice(1).join(' ')); }
function labelOf(s, a) {
  a = a == null ? '' : String(a); var out = '';
  (W.MENU || []).forEach(function (g) {
    if (out) return;
    if (g.go && g.go[0] === s && !a) out = g.t;
    (g.items || []).forEach(function (it) { if (!out && it[0] !== 'sec' && it[1] === s && String(it[2] || '') === a) out = it[0]; });
  });
  return out;
}
function setTitle(t, own) {
  if (own) CF.ownTitle = true;
  CF.title = t || CF.title; var e = $('cf-title'); if (e) e.textContent = CF.title;
  var c = $('cf-cp'); if (c) c.textContent = CF.title;
  try { D.title = CF.title + ' - ' + company(); } catch (x) {}
}
function closeDD() { var d = $('cf-dd'); if (d) d.remove(); var u = $('cf-um'); if (u) u.remove(); }
function openDD(g, gh) {
  var was = $('cf-dd'); var same = was && was.dataset.k === g.id; closeDD(); if (same) return;
  var gi = g.querySelector('.gi'); if (!gi) return;
  var dd = D.createElement('div'); dd.id = 'cf-dd'; dd.dataset.k = g.id; dd.setAttribute('role', 'menu');
  dd.innerHTML = gi.innerHTML; dd.querySelectorAll('[id]').forEach(function (x) { x.removeAttribute('id'); });
  D.body.appendChild(dd);
  var r = gh.getBoundingClientRect();
  dd.style.top = (r.bottom + 6) + 'px'; dd.style.left = Math.max(8, Math.min(r.left, W.innerWidth - dd.offsetWidth - 8)) + 'px';
  dd.addEventListener('click', function (e) { if (e.target.closest('a')) setTimeout(closeDD, 0); });
}
function userMenu(ev) {
  ev.stopPropagation();
  var was = $('cf-um'); closeDD(); if (was) return;
  var u = D.createElement('div'); u.id = 'cf-um';
  var r = ev.currentTarget.getBoundingClientRect(); u.style.top = (r.bottom + 6) + 'px';
  u.innerHTML = '<div style="padding:8px 12px;color:#94a3b8;font-size:12px">' + esc(me().username || '') + ' &middot; ' + esc(me().role || '') + '</div>' +
    (typeof W.chpw === 'function' ? '<a id="cf-um1">Change my password</a>' : '') + (typeof W.logout === 'function' ? '<a id="cf-um3">Log out</a>' : '');
  D.body.appendChild(u);
  if ($('cf-um1')) $('cf-um1').onclick = function () { closeDD(); W.chpw(); };

  if ($('cf-um3')) $('cf-um3').onclick = function () { closeDD(); W.logout(); };
}
function markGroup() {
  D.querySelectorAll('#cf-top nav a.gh').forEach(function (a) { a.classList.remove('cf-on'); });
  var on = D.querySelector('#cf-top nav .gi a.on'); if (on) { var g = on.closest('.grp'); if (g) { var gh = g.querySelector('a.gh'); if (gh) gh.classList.add('cf-on'); } }
}
function decorate() {
  if (!CF.on) { D.body.classList.remove('cfm'); classicBtn(); return; }
  D.body.classList.add('cfm'); fonts();
  var app = $('app'), nav = app && app.querySelector('nav');
  if (!app || !nav) return;
  if (!$('cf-top')) {
    var top = D.createElement('div'); top.id = 'cf-top';
    top.innerHTML = '<div class="cf-brand" id="cf-brand" title="Dashboard"><span class="cf-logo">' + esc(initials()) + '</span><b>' + esc(initials()) + '</b></div>';
    app.insertBefore(top, app.firstChild); top.appendChild(nav);
    var right = D.createElement('div'); right.className = 'cf-right';
    right.innerHTML = '<span class="cf-chip" id="cf-rf" role="button" tabindex="0" title="Load this page again">' + ic('refresh', 15) + ' Refresh</span>' +
      '<span class="cf-chip" id="cf-usr" role="button" tabindex="0">' + ic('user', 15) + ' ' + esc(me().username || 'user') + '</span>' +
      (typeof W.logout === 'function' ? '<span class="cf-chip out" id="cf-lo" role="button" tabindex="0">' + ic('logout', 15) + ' Logout</span>' : '');
    top.appendChild(right);
    $('cf-brand').onclick = function () { W.go('dash'); };
    $('cf-rf').onclick = function () { W.go(CF.cur[0], CF.cur[1] === '' ? undefined : CF.cur[1]); };
    $('cf-usr').onclick = userMenu;
    if ($('cf-lo')) $('cf-lo').onclick = function () { W.logout(); };
    nav.addEventListener('scroll', closeDD);
  }
  nav.querySelectorAll('.grp').forEach(function (g) {
    var gh = g.querySelector('a.gh'); if (!gh || gh.getAttribute('data-cf')) return;
    gh.setAttribute('data-cf', '1'); var k = g.id.replace(/^grp_/, '');
    gh.onclick = function (e) { if (W.innerWidth <= 800) { if (typeof W.tg === 'function') W.tg(k); return; } e.preventDefault(); e.stopPropagation(); openDD(g, gh); };
  });
  header(); statusBar(); watchMain();
}
function header() {
  var mn = main(); if (!mn) return;
  var bar = $('bar');
  if (!bar) {
    bar = D.createElement('div'); bar.id = 'bar'; mn.parentNode.insertBefore(bar, mn);
    bar.innerHTML = '<button id="cf-back" type="button">&larr; Back</button>';
    $('cf-back').onclick = function () { var h = CF.hist; if (h.length > 1) { h.pop(); var p = h.pop(); W.go(p[0], p[1] === '' ? undefined : p[1]); } else W.go('dash'); };
  }
  bar.style.position = 'relative';
  if (!$('cf-title')) bar.insertAdjacentHTML('beforeend', '<span id="cf-title"></span><span id="cf-co"><span class="cf-logo">' + esc(initials()) + '</span><span>' + coName() + '</span></span>');
  var co = $('cf-co'); co.style.position = 'absolute'; co.style.left = '50%'; co.style.transform = 'translateX(-50%)';
  setTitle(CF.title);
}
var MO = null;
function watchMain() {
  var mn = main(); if (!mn || (MO && MO._el === mn)) return;
  if (MO) MO.disconnect();
  MO = new MutationObserver(function () { if (CF.ownTitle) return; var h = mn.querySelector(':scope > h2'); if (h) setTitle(h.textContent.trim()); });
  MO._el = mn; MO.observe(mn, {childList: true});
}
function statusBar() {
  var s = $('cf-status'); if (!s) { s = D.createElement('div'); s.id = 'cf-status'; D.body.appendChild(s); }
  s.innerHTML = '<span class="cf-sp cf-hide-m">' + ic('monitor', 14) + ' Current Page: <b id="cf-cp">' + esc(CF.title) + '</b></span>' +
    '<span class="cf-sp" id="cf-pr"></span><span class="cf-mid" id="cf-pager"></span>' +
    '<span class="cf-end"><span class="cf-sp cf-hide-m"><i class="dot" id="cf-dot"></i><b id="cf-cn" class="cf-ok">Connected to Server</b></span>' +
    '<span class="cf-sp cf-hide-m">' + ic('user', 14) + ' User: <b>' + esc(me().username || '') + '</b></span>' +
    '<span class="cf-sp">' + ic('clock', 14) + ' Date: <b>' + dmY(today()).replace(/-/g, '/') + '</b></span>' +
    '</span>';
  sb(); pagerDraw();
}
function sb() {
  var p = $('cf-pr'); if (!p) return;
  p.innerHTML = BUSY ? '<span class="cf-busy">' + ic('refresh', 14) + '</span> Processing: <b class="cf-busy">Loading&hellip;</b>' : '<span class="cf-ok">' + ic('check', 14) + '</span> Processing: <b class="cf-ok">Done</b>';
  var d = $('cf-dot'), c = $('cf-cn'); if (d) d.className = 'dot' + (ONLINE ? '' : ' off');
  if (c) { c.textContent = ONLINE ? 'Connected to Server' : 'Server not reachable'; c.className = ONLINE ? 'cf-ok' : 'cf-r'; }
}
function toggleLook() {
  try { if (CF.on) W.localStorage.setItem('cfm_look', 'classic'); else W.localStorage.removeItem('cfm_look'); } catch (e) {}
  W.location.reload();
}
function classicBtn() {
  if ($('cf-cl') || !$('app')) return;
  var b = D.createElement('button'); b.id = 'cf-cl'; b.type = 'button'; b.textContent = 'Classic look';
  b.style.cssText = 'position:fixed;right:12px;bottom:12px;z-index:50;padding:7px 12px;border-radius:8px;border:1px solid #1f3a5f;background:#1f3a5f;color:#fff;font:600 12px system-ui;cursor:pointer';
  b.onclick = toggleLook; D.body.appendChild(b);
}

/* pager in the status bar */
var PG = null;
function pager(total, draw) { PG = {total: total, size: 100, page: 1, all: false, draw: draw}; pagerDraw(); }
function pageRows(rows) { if (!PG || PG.all) return rows; var a = (PG.page - 1) * PG.size; return rows.slice(a, a + PG.size); }
function pagerDraw() {
  var el = $('cf-pager'); if (!el) return;
  if (!PG) { el.innerHTML = ''; return; }
  if (PG.total <= PG.size) { el.innerHTML = '<span class="cf-hide-m">(Showing ' + PG.total + ' of ' + PG.total + ' entries)</span>'; return; }
  var pages = Math.ceil(PG.total / PG.size), a = PG.all ? 1 : (PG.page - 1) * PG.size + 1, b = PG.all ? PG.total : Math.min(PG.total, PG.page * PG.size);
  el.innerHTML = '<button class="cf-pg" id="cf-pp" type="button"' + (PG.all || PG.page <= 1 ? ' disabled' : '') + '>&lsaquo; Prev</button><span>Page <b>' + (PG.all ? 1 : PG.page) + '</b> of ' + (PG.all ? 1 : pages) + '</span>' +
    '<button class="cf-pg" id="cf-pn" type="button"' + (PG.all || PG.page >= pages ? ' disabled' : '') + '>Next &rsaquo;</button><button class="cf-pg all" id="cf-pa" type="button">' + ic('eye', 12) + ' ' + (PG.all ? '100 per page' : 'Show All') + '</button>' +
    '<span class="cf-hide-m">(Showing ' + (b - a + 1) + ' of ' + PG.total + ' entries)</span>';
  $('cf-pp').onclick = function () { PG.page--; PG.draw(); pagerDraw(); };
  $('cf-pn').onclick = function () { PG.page++; PG.draw(); pagerDraw(); };
  $('cf-pa').onclick = function () { PG.all = !PG.all; PG.page = 1; PG.draw(); pagerDraw(); };
}

/* ================= routing wrappers ================= */
CF.hist = [];
var _shell = W.shell;
W.shell = function () { var r = _shell.apply(this, arguments); try { decorate(); } catch (e) { console.error('[cfm] decorate', e); } return r; };
var _go = W.go;
W.go = function (s, arg) {
  closeDD(); closeModal(); PG = null; pagerDraw(); CF.ownTitle = false;
  CF.cur = [s, arg == null ? '' : arg];
  var h = CF.hist, last = h[h.length - 1]; if (!last || last[0] !== CF.cur[0] || String(last[1]) !== String(CF.cur[1])) { h.push(CF.cur); if (h.length > 40) h.shift(); }
  var lab = labelOf(s, arg); if (lab) setTitle(lab);
  var r = _go.apply(this, arguments);
  try { markGroup(); } catch (e) {}
  return r;
};
function reg(name, fn) {
  var orig = W.SCREENS[name]; CF.orig[name] = orig;
  W.SCREENS[name] = async function () {
    var args = arguments;
    if (!CF.on && orig) return orig.apply(this, args);
    try { return await fn.apply(this, args); }
    catch (e) {
      if (e && e.stale) throw e;
      if (orig && (e instanceof TypeError || e instanceof ReferenceError || e instanceof RangeError || e instanceof SyntaxError)) {
        console.error('[cfm] ' + name, e); toast('This new screen had a problem, the old screen is shown. (' + e.message + ')', 'e');
        CF.ownTitle = false; return orig.apply(this, args);
      }
      throw e;
    }
  };
}
D.addEventListener('keydown', function (e) {
  if (e.key === 'Escape') { if ($('cf-pl')) return; closeDD(); if ($('cf-modal') && !$('cf-modal').querySelector('.cf-et')) closeModal(); }
  if ((e.ctrlKey || e.metaKey) && (e.key === 'd' || e.key === 'D') && CF.ctrlD) { e.preventDefault(); CF.ctrlD(); }
});
D.addEventListener('click', function (e) { if (!e.target.closest('#cf-dd') && !e.target.closest('a.gh') && !e.target.closest('#cf-um')) closeDD(); });
W.addEventListener('resize', closeDD);

function freightTarget() {
  var t = null;
  (W.MENU || []).forEach(function (g) { (g.items || []).forEach(function (it) { if (!t && it[0] !== 'sec' && /freight/i.test(it[0]) && can(it[3])) t = [it[1], it[2]]; }); });
  return t;
}
function goFreight() { var t = freightTarget(); if (t) W.go(t[0], t[1] || undefined); }
function stmtLink(o) { return 'data-st="' + (o.t || 'a') + ':' + o.id + '"'; }
function wireStmt(root) {
  root.addEventListener('click', function (e) {
    var el = e.target.closest('[data-st]'); if (!el) return;
    var p = el.getAttribute('data-st').split(':'); if (!p[1] || p[1] === 'null') return;
    CF.st.ps = CF.st.ps || {}; CF.st.ps.pre = {t: p[0], id: +p[1]}; W.go('ledger', 'party');
  });
}
function partyCell(p, center) {
  if (!p) return '';
  if (p.multiple) return '<span class="cf-ps' + (center ? '' : ' l') + '" title="' + esc((p.names || []).join(', ')) + '"><span class="cf-code">---</span><span class="cf-party">Multiple</span></span>';
  var o = p.party_id ? {t: 'p', id: p.party_id} : p.account_id ? {t: 'a', id: p.account_id} : null;
  return '<span class="cf-ps' + (center ? '' : ' l') + '">' + (p.code ? '<span class="cf-code">' + esc(p.code) + '</span>' : '') +
    '<span' + (o ? ' class="cf-party" ' + stmtLink(o) : '') + '>' + esc(p.name) + '</span></span>' +
    ((p.head || p.city) ? '<span class="cf-mini">' + esc([p.city, p.head].filter(Boolean).join(' · ')) + '</span>' : '');
}

/* ================= CASH BOOK ================= */
async function scrCash() {
  await masters(true); setTitle('Cash Book', true);
  var S = CF.st.cb = CF.st.cb || {from: mstart(), to: today(), vno: '', o: null, book: '1100'}; if (!S.book || S.book === 'all') S.book = '1100';
  var m = main(), books = cashAccs().filter(function (a) { return a.code === '1100'; });
  m.innerHTML = banner('Cash Book (Receipts & Payments)', 'wallet') +
    '<div class="cf-actions">' + (can('post') ? '<button class="cf-btn y" id="cb_r" type="button">' + ic('plus') + ' Cash Receipt</button><button class="cf-btn r" id="cb_p" type="button">' + ic('minus') + ' Cash Payment</button>' : '') +
    (freightTarget() ? '<button class="cf-btn t" id="cb_fr" type="button">' + ic('truck') + ' Freight / Bilty Expense</button>' : '') + '</div>' +
    cards([{c: 'g', i: 'wallet', l: 'Cash Balance', s: '', id: 'cb_c1'}, {c: 'b', i: 'down', l: 'Total Receipts', id: 'cb_c2'}, {c: 'y', i: 'up', l: 'Total Payments', id: 'cb_c3'}, {c: 'p', i: 'list', l: 'Vouchers', id: 'cb_c4'}]) +
    '<div class="cf-filter"><label>From Date<input type="date" id="cb_f1" value="' + S.from + '"></label><label>To Date<input type="date" id="cb_f2" value="' + S.to + '"></label>' +
    '<label>Voucher No<input id="cb_f3" placeholder="e.g. RV-0012" value="' + esc(S.vno) + '"></label><label class="w2">Account' + pkHtml('cb_f4', 'Search account...') + '</label>' +
    '<label>Book<select id="cb_f5">' + books.map(function (a) { return '<option value="' + esc(a.code) + '"' + (S.book === a.code ? ' selected' : '') + '>' + esc(a.code + ' ' + a.name) + '</option>'; }).join('') + '</select></label>' +
    '<button class="cf-btn y" id="cb_go" type="button">' + ic('filter') + ' Generate</button></div>' + panel('Cash entries', 'receipt', 'cb_t');
  var pk = picker($('cb_f4'), {value: S.o, onPick: function () { draw(); }, onClear: function () { draw(); }});
  if (S.book) $('cb_f5').value = S.book;
  if ($('cb_r')) $('cb_r').onclick = function () { cashForm('in'); };
  if ($('cb_p')) $('cb_p').onclick = function () { cashForm('out'); };
  if ($('cb_fr')) $('cb_fr').onclick = goFreight;
  $('cb_go').onclick = function () { load().catch(fail); };
  $('cb_f3').addEventListener('input', function () { S.vno = this.value; draw(); });
  onEnter(['cb_f1', 'cb_f2'], function () { load().catch(fail); });
  $('cb_f5').onchange = function () { load().catch(fail); };
  wireX(m, function () {
    var rows = S.rows || []; if (!rows.length) return null;
    return {name: 'cash_book_' + S.from + '_' + S.to + '.csv', rows: [['Date', 'Voucher No', 'Type', 'Party code', 'Party', 'Description', 'Receipt', 'Payment', 'Source', 'Status']].concat(rows.map(function (r) {
      return [dmY(r.date), r.vno, r.type, r.party.code || '', r.party.name, r.narration, r.receipt || '', r.payment || '', r.source, r.status]; })).concat([['', '', '', '', '', 'Total', sum(rows, function (r) { return r.receipt; }), sum(rows, function (r) { return r.payment; }), '', '']])};
  });
  wireStmt($('cb_t'));
  $('cb_t').addEventListener('click', function (e) {
    var b = e.target.closest('[data-act]'), v = e.target.closest('.cf-vno'); var id = b ? +b.getAttribute('data-id') : v ? +v.getAttribute('data-v') : 0; if (!id) return;
    var r = (S.data && S.data.rows || []).filter(function (x) { return x.journal_id === id; })[0]; var act = b ? b.getAttribute('data-act') : 'view';
    if (act === 'view') viewDoc('voucher', id, 'Voucher ' + (r ? r.vno : ''));
    else if (act === 'print') printDoc('voucher', id);
    else if (act === 'del' && r) delVoucher(id, r.vno, function () { load().catch(fail); });
    else if (act === 'edit' && r) editCash(id, r);
  });
  function fail(e) { if (e && e.stale) return; $('cb_t').innerHTML = errHtml(e); setv('cb_t_n', '0 vouchers'); }
  async function load() {
    S.from = $('cb_f1').value || mstart(); S.to = $('cb_f2').value || today(); S.book = $('cb_f5').value || '1100';
    S.data = await busy(get('/api/cfm/cashbook?account=' + enc(S.book) + '&from=' + S.from + '&to=' + S.to)); draw();
  }
  function draw() {
    var d = S.data; if (!d) return; S.o = pk ? pk.val() : null; S.vno = $('cb_f3').value;
    var q = low(S.vno).trim(), rows = d.rows.filter(function (r) {
      if (q && low(r.vno).indexOf(q) < 0) return false;
      if (S.o) { var aid = S.o.aid || (S.o.t === 'a' ? S.o.id : null); if (!(r.party && (r.party.account_id === aid || (r.party.multiple && (r.party.names || []).indexOf(S.o.name) >= 0)))) return false; }
      return true;
    }).sort(function (a, b) { return a.date < b.date ? 1 : a.date > b.date ? -1 : b.journal_id - a.journal_id; });
    S.rows = rows;
    var bk = d.book === 'all' ? 'Cash and all banks' : (d.books[0] ? d.books[0].code + ' · ' + d.books[0].name : d.title);
    setv('cb_c1', rs(d.closing)); setv('cb_c1_s', bk); setv('cb_c2', rs(sum(rows, function (r) { return r.receipt; })));
    setv('cb_c3', rs(sum(rows, function (r) { return r.payment; }))); setv('cb_c4', rows.length);
    setv('cb_t_n', rows.length + ' voucher' + (rows.length === 1 ? '' : 's'));
    pager(rows.length, drawRows); drawRows();
  }
  function drawRows() {
    var rows = S.rows, ch = can('void');
    if (!rows.length) { $('cb_t').innerHTML = empty('No cash entries', 'Nothing matches these filters. Change the dates or clear the voucher / account box.'); return; }
    $('cb_t').innerHTML = '<table class="cf-t"><thead><tr><th>Date</th><th>Voucher No</th><th>Type</th><th class="l">Party</th><th class="l">Description</th><th class="n">Receipt (Rs)</th><th class="n">Payment (Rs)</th><th>Source</th><th>Status</th><th>Actions</th></tr></thead><tbody>' +
      pageRows(rows).map(function (r) {
        return '<tr class="' + (r.voided ? 'cf-void' : '') + '"><td>' + dmy(r.date) + '</td><td><span class="cf-vno" data-v="' + r.journal_id + '" title="View voucher">' + esc(r.vno) + '</span></td><td>' + esc(r.type) + '</td>' +
          '<td class="l">' + partyCell(r.party) + '</td><td class="l">' + esc(r.narration) + (r.invoice ? '<span class="cf-mini">Bill <span class="y">' + esc(r.invoice) + '</span></span>' : '') + '</td>' +
          '<td class="n cf-g">' + dash(r.receipt) + '</td><td class="n cf-r">' + dash(r.payment) + '</td><td><span class="cf-src ' + low(r.source) + '">' + esc(r.source) + '</span></td><td>' + stBadge(r.status) + '</td>' +
          '<td><div class="cf-acts">' + (r.can_change && ch ? abtn('edit', r.journal_id, 'b', 'edit', 'Edit') : '') + abtn('view', r.journal_id, 'p', 'eye', 'View') + abtn('print', r.journal_id, 'k', 'print', 'Print') +
          (r.can_change && ch ? abtn('del', r.journal_id, 'r', 'trash', 'Delete') : '') + '</div></td></tr>';
      }).join('') + '</tbody><tfoot><tr><td colspan="5" class="n">TOTAL:</td><td class="n cf-g">' + rs(sum(rows, function (r) { return r.receipt; })) + '</td><td class="n cf-r">' + rs(sum(rows, function (r) { return r.payment; })) + '</td><td colspan="3"></td></tr></tfoot></table>';
  }
  CF.reloadCash = function () { load().catch(fail); };
  await load().catch(fail);
}

async function delVoucher(jid, vno, after) {
  var ok = await ask('Delete voucher ' + vno + '?', 'A reversing entry is posted so the books stay correct. The voucher and its reversing entry are left out of the cash book, ledgers and every report; it is listed in Supervision > Deleted entries.', 'Delete', true);
  if (!ok) return;
  try { await send('/api/journal/' + jid + '/void'); toast(vno + ' deleted (reversed).', 'ok'); }
  catch (e) { if (e.pending) toast(e.message, 'ok'); else { toast(e.message, 'e'); return; } }
  if (after) after();
}
async function editCash(jid, row) {
  var j; try { j = await busy(get('/api/cfm/journal/' + jid)); } catch (e) { if (!e.stale) toast(e.message, 'e'); return; }
  var isBook = function (l) { return ((M.acc[l.account_id] || {}).code) === '1100'; };          // v15s: a cash deposit to a bank keeps its bank line
  var cashL = j.lines.filter(isBook);
  if (!cashL.length) cashL = j.lines.filter(function (l) { return isCash(M.acc[l.account_id]); });
  if (!cashL.length) { toast('This voucher has no cash or bank line. Open it in Journal Voucher instead.', 'e'); return; }
  var dir = sum(cashL, function (l) { return l.debit - l.credit; }) >= 0 ? 'in' : 'out';
  var lines = j.lines.filter(function (l) { return cashL.indexOf(l) < 0; }).map(function (l) { return {o: objOfLine(l), amt: dir === 'in' ? (l.credit - l.debit) : (l.debit - l.credit), desc: l.memo || j.narration}; }).filter(function (l) { return l.amt > 0; });
  cashForm(dir, {id: j.id, vno: j.vno, date: j.date, cash: (M.acc[cashL[0].account_id] || {}).code, lines: lines, narration: j.narration});
}

function cashForm(dir, edit) {
  var T = dir === 'in' ? 'Receipt' : 'Payment', L = edit ? edit.lines.slice() : [{}], books = cashAccs().filter(function (a) { return a.code === '1100'; });
  if (!L.length) L = [{}];
  var m = modal((edit ? 'Edit Cash ' : 'Add Cash ') + T, '<div class="cf-grid2"><label>Voucher Number<input value="' + esc(edit ? edit.vno + ' (a new number is given on save)' : 'New (given on save)') + '" disabled></label>' +
    '<label>Date<input type="date" id="cf_d" value="' + esc(edit ? edit.date : today()) + '"></label>' +
    '<label>' + (dir === 'in' ? 'Received in' : 'Paid from') + '<select id="cf_c">' + books.map(function (a) { return '<option value="' + esc(a.code) + '">' + esc(a.name) + '</option>'; }).join('') + '</select></label></div>' +
    '<div class="cf-sect">' + ic('list', 14) + ' Cash entries (' + T + ')</div><div style="overflow-x:auto"><table class="cf-et"><thead><tr><th>Account / party</th><th style="width:150px">Amount (Rs.)</th><th>Description</th><th style="width:46px">Action</th></tr></thead><tbody id="cf_rows"></tbody></table></div>' +
    '<div class="cf-sum" id="cf_sum"></div><div style="margin-top:10px"><button class="cf-btn sm y" id="cf_add" type="button">' + ic('plus', 13) + ' Add Row (Ctrl+D)</button></div>' +
    '<div id="cf_bills" style="margin-top:10px"></div><div id="cf_msg" class="cf-msg"></div>' + (edit ? '<p class="cf-note">Saving an edit deletes ' + esc(edit.vno) + ' with a reversing entry and posts the corrected voucher.</p>' : ''),
    '<button class="cf-btn y" id="cf_save" type="button">' + ic('check') + ' Save ' + T + '</button><button class="cf-btn ghostw" id="cf_cancel" type="button">Cancel</button>', true, false);
  if (edit && edit.cash) $('cf_c').value = edit.cash;
  $('cf_cancel').onclick = closeModal;
  var PK = [];
  function rowsHtml() {
    $('cf_rows').innerHTML = L.map(function (l, i) {
      return '<tr><td>' + pkHtml('cf_p' + i, 'Search account or party...') + '</td><td class="n"><input id="cf_a' + i + '" type="number" min="0" step="0.01" inputmode="decimal" placeholder="0.00" value="' + esc(l.amt || '') + '"></td>' +
        '<td><input id="cf_n' + i + '" placeholder="Description" value="' + esc(l.desc || '') + '"></td><td><button class="cf-x" type="button" data-rm="' + i + '" title="Remove row">' + ic('trash', 14) + '</button></td></tr>';
    }).join('');
    PK = L.map(function (l, i) {
      return picker($('cf_p' + i), {value: l.o, noCode: $('cf_c').value || '1100', onPick: function (x) { L[i].o = x; bills(); }, onClear: function () { L[i].o = null; bills(); }, next: function () { $('cf_a' + i).focus(); }});
    });
    L.forEach(function (l, i) {
      $('cf_a' + i).addEventListener('input', function () { L[i].amt = this.value; tot(); if ($('bpks') && typeof W.bpkSum === 'function') { try { W.bpkSum(); } catch (e) {} } });
      $('cf_a' + i).addEventListener('keydown', function (e) { if (e.key === 'Enter') { e.preventDefault(); $('cf_n' + i).focus(); } });
      $('cf_n' + i).addEventListener('input', function () { L[i].desc = this.value; });
      $('cf_n' + i).addEventListener('keydown', function (e) { if (e.key === 'Enter') { e.preventDefault(); if (i === L.length - 1) add(); else $('cf_p' + (i + 1)).focus(); } });
    });
    $('cf_rows').querySelectorAll('[data-rm]').forEach(function (b) { b.onclick = function () { L.splice(+b.getAttribute('data-rm'), 1); if (!L.length) L.push({}); rowsHtml(); }; });
    tot(); bills();
  }
  function add() { L.push({}); rowsHtml(); $('cf_p' + (L.length - 1)).focus(); }
  function tot() {
    var n = L.filter(function (l) { return +l.amt > 0; }).length, t = sum(L, function (l) { return l.amt; });
    $('cf_sum').innerHTML = '<span>Lines: <b>' + n + '</b></span><span>Total ' + T + ': <b>' + rs(t) + '</b></span>';
  }
  function bills() {
    var box = $('cf_bills'); if (!box) return;
    var only = L.length === 1 && L[0].o && L[0].o.t === 'p';
    if (!only || typeof W.bpkLoad !== 'function') { box.innerHTML = ''; return; }
    try { var p = W.bpkLoad('cf_bills', L[0].o.id, dir, 'cf_a0'); if (p && p.catch) p.catch(function () { box.innerHTML = ''; }); } catch (e) { box.innerHTML = ''; }
  }
  $('cf_add').onclick = add; CF.ctrlD = add;
  $('cf_save').onclick = save;
  rowsHtml(); setTimeout(function () { var f = $('cf_p0'); if (f && !edit) f.focus(); }, 30);
  async function save() {
    var date = $('cf_d').value, cash = $('cf_c').value, msgEl = $('cf_msg');
    if (!isoOk(date)) { msgEl.innerHTML = '<div class="msg e">Choose the date.</div>'; return; }
    var lines = L.filter(function (l) { return l.o || +l.amt; });
    for (var i = 0; i < lines.length; i++) {
      if (!lines[i].o) { msgEl.innerHTML = '<div class="msg e">Row ' + (L.indexOf(lines[i]) + 1) + ': choose the account or party from the list.</div>'; return; }
      if (!(+lines[i].amt > 0)) { msgEl.innerHTML = '<div class="msg e">Row ' + (L.indexOf(lines[i]) + 1) + ': enter the amount.</div>'; return; }
    }
    if (!lines.length) { msgEl.innerHTML = '<div class="msg e">Add at least one line with an account and amount.</div>'; return; }
    var btn = $('cf_save'); btn.disabled = true; btn.textContent = 'Saving...';
    var alloc;
    if (lines.length === 1 && lines[0].o.t === 'p' && typeof W.bpkGet === 'function' && $('cf_bills').innerHTML) { try { alloc = W.bpkGet(); } catch (e) { alloc = undefined; } }
    var saved = [], pend = [], notes = [];
    if (edit) {
      try { await send('/api/journal/' + edit.id + '/void'); notes.push(edit.vno + ' deleted (reversed)'); }
      catch (e) { if (e.pending) notes.push('Delete of ' + edit.vno + ' sent for approval'); else { msgEl.innerHTML = '<div class="msg e">' + esc(e.message) + ' Nothing was changed.</div>'; btn.disabled = false; btn.textContent = 'Save ' + T; return; } }
    }
    for (var k = 0; k < lines.length; k++) {
      var l = lines[k], b = {date: date, direction: dir, amount: +l.amt, cash_account: cash, narration: l.desc || ((dir === 'in' ? 'Received from ' : 'Paid to ') + l.o.name)};
      if (l.o.t === 'p') b.party_id = l.o.id; else b.account_id = l.o.id;
      if (alloc && alloc.length) b.allocations = alloc;
      try { var r = await send('/api/cashbook/entry', b); saved.push(r && (r.vno || r.number) || (l.o.name + ' ' + num(l.amt))); }
      catch (e) {
        if (e.pending) { pend.push(e.number || l.o.name); continue; }
        msgEl.innerHTML = '<div class="msg e">Row ' + (k + 1) + ' (' + esc(l.o.name) + '): ' + esc(e.message) + (saved.length + pend.length ? '<br>Rows before it were saved. Remove them before you try again.' : '') + '</div>';
        if (saved.length + pend.length) { lines.splice(0, k).forEach(function (x) { L.splice(L.indexOf(x), 1); }); rowsHtml(); }
        btn.disabled = false; btn.textContent = 'Save ' + T; if (CF.reloadCash) CF.reloadCash(); return;
      }
    }
    closeModal();
    toast((notes.length ? notes.join('. ') + '. ' : '') + (saved.length ? saved.length + ' ' + T.toLowerCase() + (saved.length > 1 ? 's' : '') + ' saved. ' : '') + (pend.length ? pend.length + ' sent for approval (' + pend.join(', ') + ').' : ''), 'ok');
    if (CF.reloadCash) CF.reloadCash();
  }
}

/* ================= JOURNAL VOUCHER ================= */
function sideOf(j, side) {
  var ls = j.lines.filter(function (l) { return side === 'd' ? l.debit > 0 : l.credit > 0; }), ids = {};
  ls.forEach(function (l) { ids[l.account_id] = l; });
  var k = Object.keys(ids);
  if (k.length === 1) { var l = ids[k[0]]; return {head: l.head, code: l.code, name: l.name, o: objOfLine(l), city: l.city}; }
  if (!k.length) return {head: '-', code: '', name: '-'};
  return {head: 'Multiple', code: '', name: 'Multiple', multi: k.map(function (x) { return ids[x].name; })};
}
async function scrJV(openNew) {
  await masters(true); setTitle('Journal Voucher', true);
  var S = CF.st.jv = CF.st.jv || {from: mstart(), to: today(), vno: '', o: null, desc: '', amt: ''};
  if (openNew === true) return jvForm();
  var m = main();
  m.innerHTML = banner('Journal Voucher', 'book') + '<div class="cf-actions">' + (can('post') ? '<button class="cf-btn y" id="jv_new" type="button">' + ic('plus') + ' New Entry</button>' : '') +
    (freightTarget() ? '<button class="cf-btn t" id="jv_fr" type="button">' + ic('truck') + ' Freight / Bilty Expense</button>' : '') + '</div>' +
    '<div class="cf-filter"><label>Start Date<input type="date" id="jv_f1" value="' + S.from + '"></label><label>End Date<input type="date" id="jv_f2" value="' + S.to + '"></label>' +
    '<label>Enter Voucher No<input id="jv_f3" placeholder="e.g. JV-0012" value="' + esc(S.vno) + '"></label><label class="w2">Enter Account' + pkHtml('jv_f4', 'Search by name, code or city...') + '</label>' +
    '<label>Description<input id="jv_f5" placeholder="Search description..." value="' + esc(S.desc) + '"></label><label>Amount<input id="jv_f6" type="number" placeholder="0.00" value="' + esc(S.amt) + '"></label>' +
    '<button class="cf-btn y" id="jv_go" type="button">' + ic('filter') + ' Generate</button></div>' + panel('Journal entries', 'list', 'jv_t');
  var pk = picker($('jv_f4'), {value: S.o, onPick: function () { draw(); }, onClear: function () { draw(); }});
  if ($('jv_new')) $('jv_new').onclick = function () { jvForm(); };
  if ($('jv_fr')) $('jv_fr').onclick = goFreight;
  $('jv_go').onclick = function () { load().catch(fail); };
  ['jv_f3', 'jv_f5', 'jv_f6'].forEach(function (i) { $(i).addEventListener('input', draw); });
  onEnter(['jv_f1', 'jv_f2'], function () { load().catch(fail); });
  wireStmt($('jv_t'));
  wireX(m, function () {
    var rows = S.rows || []; if (!rows.length) return null;
    return {name: 'journal_vouchers_' + S.from + '_' + S.to + '.csv', rows: [['Date', 'Voucher No', 'Debit head', 'Debit account', 'Description', 'Amount', 'Credit head', 'Credit account', 'Status']].concat(rows.map(function (j) {
      var d = sideOf(j, 'd'), c = sideOf(j, 'c'); return [dmY(j.date), j.vno, d.head, d.name, j.narration, j.total, c.head, c.name, j.status]; }))};
  });
  $('jv_t').addEventListener('click', function (e) {
    var b = e.target.closest('[data-act]'), v = e.target.closest('.cf-vno'); var id = b ? +b.getAttribute('data-id') : v ? +v.getAttribute('data-v') : 0; if (!id) return;
    var j = (S.data || []).filter(function (x) { return x.id === id; })[0]; var act = b ? b.getAttribute('data-act') : 'view';
    if (act === 'view') viewDoc('voucher', id, 'Voucher ' + (j ? j.vno : ''));
    else if (act === 'print') printDoc('voucher', id);
    else if (act === 'del' && j) delVoucher(id, j.vno, function () { load().catch(fail); });
    else if (act === 'edit' && j) jvForm(j);
  });
  function fail(e) { if (e && e.stale) return; $('jv_t').innerHTML = errHtml(e); setv('jv_t_n', '0 vouchers'); }
  async function load() { S.from = $('jv_f1').value || mstart(); S.to = $('jv_f2').value || today(); S.data = await busy(get('/api/cfm/vouchers?type=JV&from=' + S.from + '&to=' + S.to)); draw(); }
  function draw() {
    if (!S.data) return; S.o = pk ? pk.val() : null; S.vno = $('jv_f3').value; S.desc = $('jv_f5').value; S.amt = $('jv_f6').value;
    var q = low(S.vno).trim(), dq = low(S.desc).trim(), aq = String(S.amt || '').trim();
    S.rows = S.data.filter(function (j) {
      if (q && low(j.vno).indexOf(q) < 0) return false;
      if (dq && low(j.narration + ' ' + j.lines.map(function (l) { return l.memo; }).join(' ')).indexOf(dq) < 0) return false;
      if (aq && String(j.total).indexOf(aq) < 0) return false;
      if (S.o) { var aid = S.o.aid || S.o.id; if (!j.lines.some(function (l) { return l.account_id === aid; })) return false; }
      return true;
    });
    setv('jv_t_n', S.rows.length + ' voucher' + (S.rows.length === 1 ? '' : 's')); pager(S.rows.length, drawRows); drawRows();
  }
  function drawRows() {
    var rows = S.rows, ch = can('void');
    if (!rows.length) { $('jv_t').innerHTML = empty('No journal vouchers', 'Nothing matches these filters.'); return; }
    function side(s) { return s.multi ? '<span class="cf-ps" title="' + esc(s.multi.join(', ')) + '"><span class="cf-code">---</span><span class="cf-party">Multiple</span></span>' : '<span class="cf-ps">' + (s.code ? '<span class="cf-code">' + esc(s.code) + '</span>' : '') + '<span class="cf-party" ' + (s.o ? stmtLink(s.o) : '') + '>' + esc(s.name) + '</span></span>'; }
    $('jv_t').innerHTML = '<table class="cf-t"><thead><tr><th>Date</th><th>Voucher No</th><th>Debit Head</th><th>Debit Account</th><th class="l">Description</th><th class="n">Amount (Rs)</th><th>Credit Head</th><th>Credit Account</th><th>Status</th><th>Actions</th></tr></thead><tbody>' +
      pageRows(rows).map(function (j) {
        var d = sideOf(j, 'd'), c = sideOf(j, 'c');
        return '<tr class="' + (j.voided ? 'cf-void' : '') + '"><td>' + dmy(j.date) + '</td><td><span class="cf-vno" data-v="' + j.id + '">' + esc(j.vno) + '</span></td><td>' + hy(d.head) + '</td><td>' + side(d) + '</td>' +
          '<td class="l">' + esc(j.narration) + '</td><td class="n"><b>' + num(j.total) + '</b></td><td>' + hy(c.head) + '</td><td>' + side(c) + '</td><td>' + stBadge(j.status) + '</td>' +
          '<td><div class="cf-acts">' + (j.can_change && ch ? abtn('edit', j.id, 'b', 'edit', 'Edit') : '') + abtn('view', j.id, 'p', 'eye', 'View') + abtn('print', j.id, 'k', 'print', 'Print') + (j.can_change && ch ? abtn('del', j.id, 'r', 'trash', 'Delete') : '') + '</div></td></tr>';
      }).join('') + '</tbody><tfoot><tr><td colspan="5" class="n">TOTAL:</td><td class="n">' + rs(sum(rows.filter(function (j) { return !j.voided && j.status !== 'Reversal'; }), function (j) { return j.total; })) + '</td><td colspan="4"></td></tr></tfoot></table>';
  }
  await load().catch(fail);
}
function jvPairs(j) {
  var dr = j.lines.filter(function (l) { return l.debit > 0; }), cr = j.lines.filter(function (l) { return l.credit > 0; }), rows = [];
  if (dr.length === cr.length && dr.every(function (l, i) { return Math.abs(l.debit - cr[i].credit) < 0.005; })) {
    dr.forEach(function (l, i) { rows.push({d: objOfLine(l), c: objOfLine(cr[i]), amt: l.debit, desc: l.memo || cr[i].memo || ''}); });
  } else if (dr.length === 1) {
    cr.forEach(function (l, i) { rows.push({d: i ? null : objOfLine(dr[0]), c: objOfLine(l), amt: l.credit, desc: l.memo || '', dAmt: i ? 0 : dr[0].debit}); });
    rows[0].mixed = true;
  } else {
    dr.forEach(function (l) { rows.push({d: objOfLine(l), c: null, amt: l.debit, desc: l.memo || ''}); });
    cr.forEach(function (l) { rows.push({d: null, c: objOfLine(l), amt: l.credit, desc: l.memo || ''}); });
  }
  return rows;
}
function jvForm(edit) {
  setTitle(edit ? 'Edit Journal Voucher' : 'New Journal Voucher', true); PG = null; pagerDraw();
  var R = edit ? jvPairs(edit) : [{}, {}];
  if (edit && R.some(function (r) { return r.mixed; })) { R = []; edit.lines.forEach(function (l) { R.push(l.debit > 0 ? {d: objOfLine(l), c: null, amt: l.debit, desc: l.memo} : {d: null, c: objOfLine(l), amt: l.credit, desc: l.memo}); }); }
  var m = main();
  m.innerHTML = '<div class="cf-banner left"><div class="cf-bt">' + ic('book', 21) + '<span>' + esc(edit ? 'Edit Journal Voucher ' + edit.vno : 'New Journal Voucher') + '</span></div><div></div><div class="cf-bx"><button class="cf-btn sm r" id="jv_x" type="button" title="Close">' + ic('x', 14) + '</button></div></div>' +
    '<div class="cf-panel" style="padding:16px"><div class="cf-grid2"><label>Voucher Number<input value="' + esc(edit ? edit.vno + ' (a new number is given on save)' : 'New (given on save)') + '" disabled></label>' +
    '<label>Date<input type="date" id="jv_d" value="' + esc(edit ? edit.date : today()) + '"></label><label style="grid-column:span 2">Narration<input id="jv_n" placeholder="What is this entry for?" value="' + esc(edit ? edit.narration : '') + '"></label></div>' +
    '<div class="cf-sect">' + ic('list', 14) + ' Journal entries <small id="jv_cnt" style="color:#94a3b8;text-transform:none;letter-spacing:0"></small></div>' +
    '<div style="overflow-x:auto"><table class="cf-et"><thead><tr><th style="width:34px">#</th><th>Debit account (receiver)</th><th>Credit account (giver)</th><th style="width:150px">Amount</th><th>Description</th><th style="width:46px">Action</th></tr></thead><tbody id="jv_rows"></tbody></table></div>' +
    '<div class="cf-sum" id="jv_sum"></div><div style="margin-top:10px"><button class="cf-btn sm y" id="jv_add" type="button">' + ic('plus', 13) + ' Add Row (Ctrl+D)</button></div>' +
    '<p class="cf-note">Each row moves the amount from the credit account (giver) to the debit account (receiver). For a one-to-many entry leave one side empty on the extra rows; total debit must equal total credit.' + (edit ? ' Saving deletes ' + esc(edit.vno) + ' with a reversing entry and posts the corrected voucher.' : '') + '</p>' +
    '<div id="jv_msg" class="cf-msg"></div><div style="display:flex;gap:10px;justify-content:space-between;border-top:1px solid var(--cf-line);padding-top:12px;margin-top:6px">' +
    '<button class="cf-btn ghostw" id="jv_c" type="button">Cancel</button><button class="cf-btn y" id="jv_s" type="button">' + ic('check') + ' Save Voucher</button></div></div>';
  $('jv_x').onclick = $('jv_c').onclick = function () { scrJV().catch(function (e) { if (!e.stale) toast(e.message, 'e'); }); };
  function rows() {
    $('jv_rows').innerHTML = R.map(function (r, i) {
      return '<tr><td style="text-align:center;color:#94a3b8">' + (i + 1) + '</td><td>' + pkHtml('jv_dp' + i, 'Search debit...') + '</td><td>' + pkHtml('jv_cp' + i, 'Search credit...') + '</td>' +
        '<td class="n"><input id="jv_a' + i + '" type="number" min="0" step="0.01" inputmode="decimal" placeholder="0" value="' + esc(r.amt || '') + '"></td><td><input id="jv_s' + i + '" placeholder="Description" value="' + esc(r.desc || '') + '"></td>' +
        '<td><button class="cf-x" type="button" data-rm="' + i + '" title="Remove row">' + ic('trash', 14) + '</button></td></tr>';
    }).join('');
    R.forEach(function (r, i) {
      picker($('jv_dp' + i), {value: r.d, onPick: function (x) { R[i].d = x; tot(); }, onClear: function () { R[i].d = null; tot(); }, next: function () { $('jv_cp' + i).focus(); }});
      picker($('jv_cp' + i), {value: r.c, onPick: function (x) { R[i].c = x; tot(); }, onClear: function () { R[i].c = null; tot(); }, next: function () { $('jv_a' + i).focus(); }});
      $('jv_a' + i).addEventListener('input', function () { R[i].amt = this.value; tot(); });
      $('jv_a' + i).addEventListener('keydown', function (e) { if (e.key === 'Enter') { e.preventDefault(); $('jv_s' + i).focus(); } });
      $('jv_s' + i).addEventListener('input', function () { R[i].desc = this.value; });
      $('jv_s' + i).addEventListener('keydown', function (e) { if (e.key === 'Enter') { e.preventDefault(); if (i === R.length - 1) add(); else $('jv_dp' + (i + 1)).focus(); } });
    });
    $('jv_rows').querySelectorAll('[data-rm]').forEach(function (b) { b.onclick = function () { R.splice(+b.getAttribute('data-rm'), 1); if (!R.length) R.push({}); rows(); }; });
    tot();
  }
  function totals() { var d = 0, c = 0; R.forEach(function (r) { var a = +r.amt || 0; if (r.d) d += a; if (r.c) c += a; }); return {d: Math.round(d * 100) / 100, c: Math.round(c * 100) / 100}; }
  function tot() {
    var t = totals(), ok = t.d === t.c && t.d > 0;
    $('jv_cnt').textContent = '(' + R.length + ' row' + (R.length === 1 ? '' : 's') + ')';
    var s = $('jv_sum'); s.className = 'cf-sum' + (ok || (!t.d && !t.c) ? '' : ' bad');
    s.innerHTML = '<span>Total debit: <b>' + rs(t.d) + '</b> &nbsp; Total credit: <b>' + rs(t.c) + '</b></span><span>' + (ok ? 'Balanced' : (!t.d && !t.c ? 'Total Amount: <b>Rs. 0</b>' : 'Difference: <b>' + rs(Math.abs(t.d - t.c)) + '</b>')) + '</span>';
  }
  function add() { R.push({}); rows(); $('jv_dp' + (R.length - 1)).focus(); }
  $('jv_add').onclick = add; CF.ctrlD = add;
  $('jv_s').onclick = async function () {
    var msg = $('jv_msg'), date = $('jv_d').value, nar = $('jv_n').value.trim(), lines = [];
    if (!isoOk(date)) { msg.innerHTML = '<div class="msg e">Choose the date.</div>'; return; }
    for (var i = 0; i < R.length; i++) {
      var r = R[i], a = +r.amt || 0;
      if (!r.d && !r.c && !a) continue;
      if (!(a > 0)) { msg.innerHTML = '<div class="msg e">Row ' + (i + 1) + ': enter the amount.</div>'; return; }
      if (!r.d && !r.c) { msg.innerHTML = '<div class="msg e">Row ' + (i + 1) + ': choose the debit and / or credit account from the list.</div>'; return; }
      [['d', 'debit'], ['c', 'credit']].forEach(function (s) {
        var o = r[s[0]]; if (!o) return; var l = {memo: r.desc || ''}; l[s[1]] = a;
        if (o.t === 'p') l.party_id = o.id; else l.account_id = o.id; lines.push(l);
      });
    }
    var t = totals();
    if (!lines.length) { msg.innerHTML = '<div class="msg e">Add at least one row.</div>'; return; }
    if (t.d !== t.c) { msg.innerHTML = '<div class="msg e">Total debit (' + rs(t.d) + ') and total credit (' + rs(t.c) + ') must be equal.</div>'; return; }
    var btn = this; btn.disabled = true;
    var note = '';
    if (edit) {
      try { await send('/api/journal/' + edit.id + '/void'); note = edit.vno + ' deleted (reversed). '; }
      catch (e) { if (e.pending) note = 'Delete of ' + edit.vno + ' sent for approval. '; else { msg.innerHTML = '<div class="msg e">' + esc(e.message) + ' Nothing was changed.</div>'; btn.disabled = false; return; } }
    }
    try {
      await send('/api/vouchers/journal', {date: date, narration: nar || (R[0] && R[0].desc) || 'Journal voucher', lines: lines});
      toast(note + 'Journal voucher saved.', 'ok');
    } catch (e) {
      if (!e.pending) { msg.innerHTML = '<div class="msg e">' + esc(note + e.message) + '</div>'; btn.disabled = false; return; }
      toast(note + e.message, 'ok');
    }
    CF.st.jv = CF.st.jv || {}; if (date < (CF.st.jv.from || date)) CF.st.jv.from = date; if (date > (CF.st.jv.to || date)) CF.st.jv.to = date;
    scrJV().catch(function () {});
  };
  rows(); setTimeout(function () { if (!edit && $('jv_dp0')) $('jv_dp0').focus(); }, 30);
}

/* ================= PARTY / ACCOUNT STATEMENT ================= */
async function scrParty(pre) {
  await masters(true);
  var S = CF.st.ps = CF.st.ps || {from: mstart(), to: today(), o: null, det: false};
  if (S.pre) { pre = S.pre; S.pre = null; }
  if (pre && typeof pre === 'object') { var px = pre.t === 'p' ? M.party[pre.id] : M.acc[pre.id]; if (px) S.o = {t: pre.t, id: pre.id, aid: pre.t === 'p' ? px.account_id : px.id, name: px.name}; }
  else if (pre && /^\d+$/.test(String(pre))) { var pp = M.party[+pre]; if (pp) { S.o = {t: 'p', id: pp.id, aid: pp.account_id, name: pp.name}; if (S.from === mstart()) S.from = '2000-01-01'; } }
  var title = CF.cur[1] === 'party' ? 'Party Statement' : 'Account Statement'; setTitle(title, true);
  var m = main();
  m.innerHTML = '<div class="cf-filter"><label>From Date<input type="date" id="ps_f1" value="' + S.from + '"></label><label>To Date<input type="date" id="ps_f2" value="' + S.to + '"></label>' +
    '<label class="w2">Subsidiary Account' + pkHtml('ps_f3', 'Search by name or code...') + '</label><label class="chk"><input type="checkbox" id="ps_f4"' + (S.det ? ' checked' : '') + '> Detailed</label>' +
    '<button class="cf-btn y" id="ps_go" type="button">' + ic('chart') + ' Generate</button></div><div id="ps_r">' + empty() + '</div>';
  var pk = picker($('ps_f3'), {value: S.o, onPick: function () { run(); }});
  $('ps_go').onclick = run; $('ps_f4').onchange = function () { S.det = this.checked; if (S.L) draw(); };
  onEnter(['ps_f1', 'ps_f2'], run);
  async function run() {
    S.o = pk.val(); S.from = $('ps_f1').value || mstart(); S.to = $('ps_f2').value || today();
    if (!S.o) { toast('Choose an account from the list first.', 'e'); $('ps_f3').focus(); return; }
    var url = '/api/ledger?' + (S.o.t === 'p' ? 'party_id=' + S.o.id : 'account_id=' + S.o.id) + '&from=' + S.from + '&to=' + S.to;
    try {
      var res = await busy(Promise.all([get(url), get('/api/cfm/vouchers?from=' + S.from + '&to=' + S.to).catch(function () { return []; })]));
      S.L = res[0]; S.V = {}; S.IL = {}; (res[1] || []).forEach(function (v) { S.V[v.vno] = v; }); draw();
    } catch (e) { if (!e.stale) $('ps_r').innerHTML = errHtml(e); }
  }
  /* v12t: Detailed shows the items of every bill; the bill number opens the bill */
  function fq3(n) { return (+n || 0).toLocaleString('en-US', {maximumFractionDigits: 3}); }
  function itemName(l) { return (l.item + (l.brand && String(l.item).indexOf(l.brand) < 0 ? ' ' + l.brand : '') + (l.weight_kg ? ' ' + l.weight_kg + ' kg' : '')).trim(); }
  function refCell(r, v) {
    if (v && v.invoice_id) return '<span class="cf-vno cf-inv" data-i="' + v.invoice_id + '" title="Open the bill">' + esc(v.invoice || r.vno) + '</span>' +
      (v.invoice && v.invoice !== r.vno ? '<span class="cf-mini"><span class="cf-vno" data-v="' + v.id + '" title="Open the voucher">' + esc(r.vno) + '</span></span>' : '');
    return v ? '<span class="cf-vno" data-v="' + v.id + '">' + esc(r.vno) + '</span>' : esc(r.vno);
  }
  function billItems(id) {
    var L = (S.IL || {})[id];
    if (!L) return '<span class="cf-mini">Loading items...</span>';
    if (!L.length) return '';
    return '<table class="cf-items"><tr><th>Item</th><th class="n">Qty</th><th class="n">Rate</th><th class="n">Amount</th></tr>' + L.map(function (l) {
      return '<tr><td>' + esc(itemName(l)) + '</td><td class="n">' + fq3(l.qty) + ' ' + esc(l.unit) + (l.kg && l.unit === 'bag' ? ' <span>(' + fq3(l.kg) + ' kg)</span>' : '') + '</td>' +
        '<td class="n">' + num(l.rate) + '</td><td class="n">' + num(l.amount) + '</td></tr>';
    }).join('') + '</table>';
  }
  function loadItems() {
    S.IL = S.IL || {};
    var need = [];
    (S.L.rows || []).forEach(function (r) { var v = S.V[r.vno]; if (v && v.invoice_id && !S.IL[v.invoice_id] && need.indexOf(v.invoice_id) < 0) need.push(v.invoice_id); });
    if (!need.length || S.ilBusy) return;
    need = need.slice(0, 600); S.ilBusy = 1;
    get('/api/cfm/invoice-lines?deleted=1&ids=' + need.join(',')).then(function (d) {
      need.forEach(function (i) { S.IL[i] = []; });
      (d || []).forEach(function (l) { (S.IL[l.invoice_id] = S.IL[l.invoice_id] || []).push(l); });
      S.ilBusy = 0; if ($('ps_t')) draw();
    }).catch(function (e) { S.ilBusy = 0; if (!e.stale) { need.forEach(function (i) { S.IL[i] = []; }); if ($('ps_t')) draw(); } });
  }
  if (!$('cfitcss')) {
    var cs = D.createElement('style'); cs.id = 'cfitcss';
    cs.textContent = '.cf-items{border-collapse:collapse;margin:5px 0 2px;font-size:11.5px;min-width:320px;background:#f8fafc;border-radius:6px}' +
      '.cf-items th{font-size:10.5px;color:#64748b;font-weight:600;text-align:left;padding:2px 8px;border-bottom:1px solid #e2e8f0;background:none;text-transform:none}' +
      '.cf-items td{padding:2px 8px;color:#334155;border:0}.cf-items .n{text-align:right;white-space:nowrap}.cf-items td span{color:#94a3b8}.cf-inv{cursor:pointer;text-decoration:underline}';
    D.head.appendChild(cs);
  }
  function draw() {
    var L = S.L, aid = S.o.aid || (S.o.t === 'a' ? S.o.id : null), a = M.acc[aid] || {}, h = headOf(a) || {}, p = S.o.t === 'p' ? M.party[S.o.id] : null;
    var rows = L.rows || [];
    $('ps_r').innerHTML = '<div class="cf-panel"><div class="cf-hd"><span class="p">Statement for:</span><span class="t">' + esc(L.account && L.account.name || S.o.name) + '</span>' + (h.name ? '<span class="cf-badge y">' + esc(h.name) + '</span>' : '') +
      (a.code ? '<span class="cf-code">' + esc(a.code) + '</span>' : '') + (p && p.city ? '<span class="p">' + esc(p.city) + (p.phone ? ' · ' + esc(p.phone) : '') + '</span>' : '') +
      '<span class="p">&middot; Period: ' + dmy(S.from) + ' to ' + dmY(S.to) + '</span><span class="sp"></span><span class="cf-bx" style="display:flex;gap:6px">' +
      '<button class="cf-btn sm y" id="ps_full" type="button">' + ic('expand', 13) + ' Full View</button><button class="cf-btn sm r" data-x="pdf" type="button">' + ic('file', 13) + ' Print PDF</button>' +
      (S.o.t === 'p' ? '<button class="cf-btn sm b" id="ps_ur" type="button" title="Statement for the customer in English, Roman Urdu and Urdu">' + ic('file', 13) + ' Customer copy (Urdu)</button>' : '') + '<button class="cf-btn sm g" data-x="excel" type="button">' + ic('file', 13) + ' Excel</button></span></div>' +
      '<div class="cf-tw' + (S.full ? ' tall' : '') + '" id="ps_t"><table class="cf-t"><thead><tr><th>Date</th><th class="l">Description</th><th>Reference</th><th class="n">Debit</th><th class="n">Credit</th><th class="n">Balance</th></tr></thead><tbody>' +
      '<tr class="cf-open"><td colspan="5" class="n">OPENING BALANCE</td><td class="n">' + drcr(L.opening) + '</td></tr>' +
      rows.map(function (r, ri) {
        var v = S.V[r.vno], contra = '';
        if (v) {
          var others = v.lines.filter(function (l) { return l.account_id !== aid; }), seen = {};
          contra = others.filter(function (l) { if (seen[l.account_id]) return false; seen[l.account_id] = 1; return true; }).slice(0, 4).map(function (l) {
            return '<span class="cf-party" ' + stmtLink(objOfLine(l)) + '>' + esc(l.name) + '</span>' + (l.city ? ' <span class="y">' + esc(l.city) + '</span>' : '') + (l.head ? ' <span>' + esc(l.head) + '</span>' : '');
          }).join(' &middot; ');
          if (S.det) { var memos = v.lines.filter(function (l) { return l.memo; }).map(function (l) { return esc(l.memo); }); if (memos.length) contra += '<br>' + memos.join(' · '); }
        }
        return '<tr class="' + (r.voided ? 'cf-void' : '') + '"><td>' + dmy(r.date) + '</td><td class="l">' + esc(r.narration) + (contra ? '<span class="cf-mini">' + contra + '</span>' : '') +
          (S.det && v ? '<span class="cf-mini">By ' + esc(v.by) + (v.approved_by ? ', approved by ' + esc(v.approved_by) : '') + (v.invoice ? ' · Bill ' + esc(v.invoice) : '') + '</span>' : '') +
          (S.det && v && v.invoice_id ? (ri && rows[ri - 1].vno === r.vno ? '<span class="cf-mini">Same bill, items shown above (paid in parts by credit days)</span>' : billItems(v.invoice_id)) : '') + '</td>' +
          '<td>' + refCell(r, v) + '</td><td class="n cf-g">' + dash(r.debit) + '</td><td class="n cf-r">' + dash(r.credit) + '</td><td class="n"><b>' + drcr(r.balance) + '</b></td></tr>';
      }).join('') +
      '</tbody><tfoot><tr><td colspan="3" class="n">TOTAL</td><td class="n cf-g">' + num(L.total_debit) + '</td><td class="n cf-r">' + num(L.total_credit) + '</td><td class="n">' + drcr(L.closing) + '</td></tr></tfoot></table></div></div>';
    if (W.pdcMemo) $('ps_r').insertAdjacentHTML('beforeend', W.pdcMemo(L));   // v11u: cheques not yet realised (not in the balance)
    $('ps_full').onclick = function () { // v17fv: Full View - the whole statement with every bill's items, full screen in a new tab (phone too)
    var w = W.open('', '_blank');
    if (!w) { toast('Allow pop-ups for this site, then press Full View again.', 'e'); return; }
    try { w.document.write('<!doctype html><meta name="viewport" content="width=device-width,initial-scale=1"><title>Statement</title><p style="font:16px system-ui,sans-serif;padding:24px">Loading the full statement...</p>'); } catch (e0) {}
    var need = [], load = Promise.resolve();
    rows.forEach(function (r) { var v = S.V[r.vno]; if (v && v.invoice_id && !(S.IL && S.IL[v.invoice_id]) && need.indexOf(v.invoice_id) < 0) need.push(v.invoice_id); });
    for (var c = 0; c < need.length; c += 300) (function (part) {
      load = load.then(function () {
        return get('/api/cfm/invoice-lines?deleted=1&ids=' + part.join(',')).then(function (d) {
          var m = {}; (d || []).forEach(function (l) { (m[l.invoice_id] = m[l.invoice_id] || []).push(l); });
          S.IL = S.IL || {}; part.forEach(function (i) { if (!S.IL[i]) S.IL[i] = m[i] || []; });
        });
      });
    })(need.slice(c, c + 300));
    load.catch(function () {}).then(function () {
      var nm = L.account && L.account.name || S.o.name;
      function items(id) {
        var IL = (S.IL || {})[id] || [];
        if (!IL.length) return '';
        return '<table class="it"><tr><th>Item</th><th class="n">Qty</th><th class="n">Rate</th><th class="n">Amount</th></tr>' + IL.map(function (l) {
          return '<tr><td>' + esc(itemName(l)) + '</td><td class="n">' + fq3(l.qty) + ' ' + esc(l.unit) + (l.kg && l.unit === 'bag' ? ' (' + fq3(l.kg) + ' kg)' : '') + '</td>' +
            '<td class="n">' + num(l.rate) + '</td><td class="n">' + num(l.amount) + '</td></tr>';
        }).join('') + '</table>';
      }
      var body = rows.map(function (r, ri) {
        var v = S.V[r.vno], d = '', ref = esc(r.vno);
        if (v) {
          var seen = {};
          d = v.lines.filter(function (l) { if (l.account_id === aid || seen[l.account_id]) return false; seen[l.account_id] = 1; return true; }).slice(0, 4)
            .map(function (l) { return esc(l.name) + (l.city ? ' (' + esc(l.city) + ')' : ''); }).join(' &middot; ');
          var memos = v.lines.filter(function (l) { return l.memo; }).map(function (l) { return esc(l.memo); });
          if (memos.length) d += (d ? '<br>' : '') + memos.join(' &middot; ');
          if (v.invoice_id) ref = '<a href="/print/invoice/' + v.invoice_id + '" target="_blank">' + esc(v.invoice || r.vno) + '</a>';
          else if (v.id) ref = '<a href="/print/voucher/' + v.id + '" target="_blank">' + esc(r.vno) + '</a>';
        }
        var it = v && v.invoice_id ? (ri && rows[ri - 1].vno === r.vno ? '<div class="m">Same bill, items shown above</div>' : items(v.invoice_id)) : '';
        return '<tr' + (r.voided ? ' class="vd"' : '') + '><td class="dt c-dt">' + dmY(r.date) + '</td><td class="c-ds">' + esc(r.narration) + (d ? '<div class="m">' + d + '</div>' : '') + it + '</td>' +
          '<td class="dt c-ref">' + ref + '</td><td class="n dr c-dr">' + dash(r.debit) + '</td><td class="n cr c-cr">' + dash(r.credit) + '</td><td class="n b c-bal">' + drcr(r.balance) + '</td></tr>';
      }).join('');
      var css = '*{box-sizing:border-box}body{margin:0;font:14px/1.45 system-ui,-apple-system,"Segoe UI",Roboto,Arial,sans-serif;color:#0f172a;background:#fff}' +
        '.bar{position:sticky;top:0;z-index:2;display:flex;flex-wrap:wrap;gap:6px 10px;align-items:center;padding:10px 14px;background:#0f2a4a;color:#fff}' +
        '.bar b{font-size:16px}.bar span{opacity:.85;font-size:13px}.bar .sp{flex:1}' +
        '.bar button{font:inherit;font-size:13px;padding:7px 14px;border:0;border-radius:6px;background:#fbbf24;color:#111;cursor:pointer}.bar button.c{background:#e2e8f0}' +
        '.hd{padding:8px 14px;color:#475569;font-size:13px;border-bottom:1px solid #e2e8f0}.tw{overflow-x:auto}' +
        '.t{width:100%;border-collapse:collapse}.t th{background:#f1f5f9;color:#334155;font-size:12px;text-transform:uppercase;padding:8px 10px;text-align:left;border-bottom:1px solid #cbd5e1;white-space:nowrap}' +
        '.t td{padding:8px 10px;border-bottom:1px solid #e2e8f0;vertical-align:top}.t th.n,.n{text-align:right;white-space:nowrap}.dt{white-space:nowrap}' +
        '.dr{color:#15803d}.cr{color:#b91c1c}.b{font-weight:700}.m{color:#64748b;font-size:12px;margin-top:2px}.op td,tfoot td{background:#f8fafc;font-weight:700}' +
        '.vd td{color:#94a3b8;text-decoration:line-through}' +
        '.it{border-collapse:collapse;margin:6px 0 2px;font-size:12.5px;background:#f8fafc;width:100%;max-width:560px}' +
        '.it th{font-size:11px;color:#64748b;text-align:left;padding:3px 8px;border-bottom:1px solid #e2e8f0;font-weight:600}.it td{padding:3px 8px;border:0}a{color:#1d4ed8}' +
        '@media (max-width:640px){body{font-size:13px}.t,.t tbody,.t tfoot{display:block}.t thead{display:none}' +
        '.t>tbody>tr,.t>tfoot>tr{display:grid;grid-template-columns:repeat(3,minmax(0,1fr));gap:4px 10px;padding:9px 12px;border-bottom:1px solid #e2e8f0}' +
        '.t>tbody>tr>td,.t>tfoot>tr>td{display:block;border:0;padding:0;text-align:left;white-space:normal}.op td,tfoot td{background:none}.op,tfoot tr{background:#f8fafc}' +
        '.c-dt{grid-column:1/3;grid-row:1;font-weight:600}.t td.c-ref{grid-column:3;grid-row:1;text-align:right}.c-ds{grid-column:1/-1}.c-lbl{grid-column:1/-1}.op .c-lbl{grid-column:1/3}' +
        '.c-dr:before,.c-cr:before,.c-bal:before{display:block;font-size:10.5px;color:#64748b;font-weight:400;text-transform:uppercase}' +
        '.c-dr:before{content:"Debit"}.c-cr:before{content:"Credit"}.c-bal:before{content:"Balance"}.it{font-size:12px;max-width:none}}' +
        '@media print{.bar button{display:none}.bar{position:static;background:#fff;color:#000}}';
      var html = '<!doctype html><html><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><title>' + esc(nm) + ' - Statement</title><style>' + css + '</style></head><body>' +
        '<div class="bar"><b>' + esc(nm) + '</b><span>' + dmY(S.from) + ' to ' + dmY(S.to) + '</span><span class="sp"></span>' +
        '<button type="button" onclick="window.print()">Print</button><button type="button" class="c" onclick="window.close()">Close</button></div>' +
        '<div class="hd">' + (a.code ? 'Code ' + esc(a.code) + ' &middot; ' : '') + (p && p.city ? esc(p.city) + (p.phone ? ' &middot; ' + esc(p.phone) : '') + ' &middot; ' : '') +
        'Closing balance <b>' + drcr(L.closing) + '</b></div>' +
        '<div class="tw"><table class="t"><thead><tr><th>Date</th><th>Description</th><th>Bill / Ref</th><th class="n">Debit</th><th class="n">Credit</th><th class="n">Balance</th></tr></thead><tbody>' +
        '<tr class="op"><td colspan="5" class="n c-lbl">OPENING BALANCE</td><td class="n b c-bal">' + drcr(L.opening) + '</td></tr>' + body +
        '</tbody><tfoot><tr><td colspan="3" class="n c-lbl">TOTAL</td><td class="n dr c-dr">' + num(L.total_debit) + '</td><td class="n cr c-cr">' + num(L.total_credit) + '</td><td class="n b c-bal">' + drcr(L.closing) + '</td></tr></tfoot></table></div>' +
        '</body></html>';
      try { w.document.open(); w.document.write(html); w.document.close(); } catch (e1) { toast('Could not open the full view: ' + e1.message, 'e'); }
    });
  };
    if ($('ps_ur')) $('ps_ur').onclick = function () { W.open('/print/statement?party_id=' + S.o.id + '&from=' + S.from + '&to=' + S.to + '&det=' + (S.det ? 1 : 0), '_blank'); };   // v12u
    wireStmt($('ps_t'));
    $('ps_t').addEventListener('click', function (e) {
      var b = e.target.closest('.cf-inv'); if (b) { viewDoc('invoice', +b.getAttribute('data-i'), 'Bill ' + b.textContent); return; }   // v12t: the bill opens at once
      var v = e.target.closest('.cf-vno'); if (v) viewDoc('voucher', +v.getAttribute('data-v'), 'Voucher ' + v.textContent);
    });
    if (S.det) loadItems();
    wireX($('ps_r'), function () {
      return {name: 'statement_' + (L.account && L.account.name || 'account').replace(/\W+/g, '_') + '_' + S.from + '_' + S.to + '.csv',
        rows: [['Statement for', L.account && L.account.name, 'From', S.from, 'To', S.to], ['Date', 'Description', 'Reference', 'Debit', 'Credit', 'Balance'], ['', 'Opening balance', '', '', '', drcr(L.opening)]]
          .concat(rows.reduce(function (o, r) {
            var v = S.V[r.vno];
            o.push([dmY(r.date), r.narration, v && v.invoice ? v.invoice : r.vno, r.debit || '', r.credit || '', drcr(r.balance)]);
            if (S.det && v && v.invoice_id) (S.IL[v.invoice_id] || []).forEach(function (l) { o.push(['', '    ' + itemName(l) + ': ' + fq3(l.qty) + ' ' + l.unit + ' x ' + l.rate + ' = ' + l.amount, '', '', '', '']); });
            return o;
          }, [])).concat([['', 'Total', '', L.total_debit, L.total_credit, drcr(L.closing)]])};
    });
    setv('cf-title', title + ': ' + esc(L.account && L.account.name || ''));
  }
  if (S.o && pre) await run(); else if (S.o && S.L && S.L.account && S.L.account.name === S.o.name) draw();
}

/* ================= HEAD STATEMENT ================= */
async function scrHead() {
  await masters(true); setTitle('Head Statement', true);
  var S = CF.st.hs = CF.st.hs || {from: mstart(), to: today(), head: 'ALL', zero: false};
  var heads = []; try { heads = await get('/api/cfm/heads'); } catch (e) { if (e.stale) return; }
  var m = main();
  m.innerHTML = '<div class="cf-filter"><label>From Date<input type="date" id="hs_f1" value="' + S.from + '"></label><label>To Date<input type="date" id="hs_f2" value="' + S.to + '"></label>' +
    '<label class="w2">Head of Account<select id="hs_f3"><option value="ALL">All Heads</option>' + heads.map(function (h) { return '<option value="' + esc(h.code) + '">' + (h.top ? '' : '&nbsp;&nbsp;&nbsp;') + esc(h.code + '  ' + h.name) + '</option>'; }).join('') + '</select></label>' +
    '<label class="chk"><input type="checkbox" id="hs_f4"' + (S.zero ? ' checked' : '') + '> Show zero</label><button class="cf-btn y" id="hs_go" type="button">' + ic('chart') + ' Generate</button></div><div id="hs_r">' + empty() + '</div>';
  $('hs_f3').value = S.head; $('hs_go').onclick = run; $('hs_f3').onchange = run; onEnter(['hs_f1', 'hs_f2'], run);
  async function run() {
    S.from = $('hs_f1').value || mstart(); S.to = $('hs_f2').value || today(); S.head = $('hs_f3').value; S.zero = $('hs_f4').checked;
    try { S.d = await busy(get('/api/cfm/head-statement?head=' + enc(S.head) + '&from=' + S.from + '&to=' + S.to + (S.zero ? '&zero=1' : ''))); draw(); }
    catch (e) { if (!e.stale) $('hs_r').innerHTML = errHtml(e); }
  }
  function draw() {
    var d = S.d, groups = [], gi = {};
    d.rows.forEach(function (r) { var k = r.head_code || '-'; if (!gi[k]) { gi[k] = {code: k, name: r.head || '-', rows: []}; groups.push(gi[k]); } gi[k].rows.push(r); });
    var t = d.totals;
    var body = groups.map(function (g) {
      var gt = {o: sum(g.rows, function (r) { return r.opening; }), d: sum(g.rows, function (r) { return r.debit; }), c: sum(g.rows, function (r) { return r.credit; }), cl: sum(g.rows, function (r) { return r.closing; })};
      return (groups.length > 1 ? '<tr class="cf-grp"><td colspan="7">' + esc(g.name) + ' <span class="cf-badge" style="margin-left:6px">' + g.rows.length + '</span></td></tr>' : '') +
        g.rows.map(function (r) {
          return '<tr><td><span class="cf-code">' + esc(r.code) + '</span></td><td class="l"><span class="cf-party" ' + stmtLink(r.party_id ? {t: 'p', id: r.party_id} : {t: 'a', id: r.account_id}) + '>' + esc(r.name) + '</span></td><td>' + esc(r.city || '-') + '</td>' +
            '<td class="n">' + drcr(r.opening) + '</td><td class="n cf-g">' + dash(r.debit) + '</td><td class="n cf-r">' + dash(r.credit) + '</td><td class="n"><b>' + drcr(r.closing) + '</b></td></tr>';
        }).join('') + (groups.length > 1 ? '<tr class="cf-sub"><td colspan="3" class="n">' + esc(g.name) + ' total</td><td class="n">' + drcr(gt.o) + '</td><td class="n">' + num(gt.d) + '</td><td class="n">' + num(gt.c) + '</td><td class="n">' + drcr(gt.cl) + '</td></tr>' : '');
    }).join('');
    $('hs_r').innerHTML = cards([{c: 'c', i: 'layers', l: 'Opening', id: 'hs_c1', v: drcr(t.opening)}, {c: 'g', i: 'down', l: 'Debit', id: 'hs_c2', v: rs(t.debit)}, {c: 'r', i: 'up', l: 'Credit', id: 'hs_c3', v: rs(t.credit)}, {c: 'y', i: 'scale', l: 'Closing', id: 'hs_c4', v: drcr(t.closing)}]) +
      '<div class="cf-panel"><div class="cf-hd"><span class="p">Head statement:</span><span class="t">' + esc(d.head.name) + '</span><span class="p">&middot; Period: ' + dmy(d.from) + ' to ' + dmY(d.to) + '</span><span class="cf-badge">' + d.rows.length + ' accounts</span><span class="sp"></span>' +
      '<span style="display:flex;gap:6px"><button class="cf-btn sm g" data-x="excel" type="button">' + ic('file', 13) + ' Excel</button><button class="cf-btn sm r" data-x="pdf" type="button">' + ic('file', 13) + ' PDF</button><button class="cf-btn sm k" data-x="print" type="button">' + ic('print', 13) + ' Print</button></span></div>' +
      '<div class="cf-tw tall" id="hs_t">' + (d.rows.length ? '<table class="cf-t"><thead><tr><th>A/C No</th><th class="l">Account Name</th><th>City</th><th class="n">Opening</th><th class="n">Debit</th><th class="n">Credit</th><th class="n">Closing</th></tr></thead><tbody>' + body +
      '</tbody><tfoot><tr><td colspan="3" class="n">GRAND TOTAL</td><td class="n">' + drcr(t.opening) + '</td><td class="n">' + num(t.debit) + '</td><td class="n">' + num(t.credit) + '</td><td class="n">' + drcr(t.closing) + '</td></tr></tfoot></table>' : empty('No accounts', 'No account under this head has entries in the period. Tick "Show zero" to list all.')) + '</div></div>';
    wireStmt($('hs_t'));
    wireX($('hs_r'), function () { return {name: 'head_statement_' + S.head + '_' + S.from + '_' + S.to + '.csv', rows: [['Head', 'A/C No', 'Account', 'City', 'Opening', 'Debit', 'Credit', 'Closing']].concat(d.rows.map(function (r) { return [r.head, r.code, r.name, r.city, r.opening, r.debit, r.credit, r.closing]; }))}; });
  }
  await run();
}

/* ================= AGING (Balance Sheet for Recovery) ================= */
var KINDS = {customer: ['Sale Aging', 'Customers'], supplier: ['Purchase Aging', 'Suppliers'], transporter: ['Transporter Aging', 'Vehicles / transporters'], all: ['Aging', 'All parties']};
var AG_CSS = '.ag-box{border:2px solid #555;border-radius:6px;margin:0 0 12px;break-inside:avoid;page-break-inside:avoid;overflow:hidden}' +
  '.ag-ph{display:flex;align-items:baseline;gap:10px;flex-wrap:wrap;background:#eef2f7;padding:6px 10px;border-bottom:1px solid #999;-webkit-print-color-adjust:exact;print-color-adjust:exact}' +
  '.ag-pn{font-weight:800;font-size:14.5px;cursor:pointer}.ag-ph small{color:#555}.ag-sp{flex:1}.ag-amt{font-size:13px}.ag-amt b{font-size:14.5px;margin-left:3px}.ag-amt.due b{color:#b91c1c}' +
  '.cf-paper .ag-box table{margin:0;table-layout:fixed;width:100%}.cf-paper .ag-box td{overflow:hidden;text-overflow:ellipsis}.cf-paper .ag-box tr:first-child th{border-top:0!important}' +
  '.ag-sec{margin:16px 0 20px}.ag-sh{background:#1e3a5f;color:#fff;font-weight:800;padding:7px 12px;border-radius:6px;margin-bottom:10px;font-size:15px;-webkit-print-color-adjust:exact;print-color-adjust:exact}' +
  '.ag-sh span{font-weight:400;font-size:12.5px;margin-left:10px}.ag-st{border-top:3px double #333;border-bottom:3px double #333;font-weight:800;padding:7px 10px;display:flex;justify-content:space-between;flex-wrap:wrap;gap:8px}' +
  '.cf-paper .ag-sum{margin-bottom:14px}.ag-hl{cursor:pointer;color:#1d4ed8!important;text-decoration:underline}';
async function scrAging(kind) {
  if (!$('ag_css')) { var st = D.createElement('style'); st.id = 'ag_css'; st.textContent = AG_CSS; D.head.appendChild(st); }   // v15t
  kind = KINDS[kind] ? kind : 'customer';
  var S = CF.st.ag = CF.st.ag || {to: today(), over: false, head: ''};
  if (S.kind !== kind) { S.kind = kind; S.d = null; S.head = ''; }
  setTitle(KINDS[kind][0], true);
  var m = main();
  m.innerHTML = '<div class="cf-filter or"><label>Head<select id="ag_f1">' + Object.keys(KINDS).map(function (k) { return '<option value="' + k + '">' + esc(KINDS[k][1]) + ' (' + esc(KINDS[k][0]) + ')</option>'; }).join('') + '</select></label>' +
    '<label>Group<select id="ag_f4"><option value="">All groups (alag alag hisse)</option></select></label>' +
    '<label class="nw">Till Date<input type="date" id="ag_f2" value="' + S.to + '"></label><label class="chk"><input type="checkbox" id="ag_f3"' + (S.over ? ' checked' : '') + '> Overdue only</label>' +
    '<button class="cf-btn y" id="ag_go" type="button">' + ic('refresh') + ' Generate</button><span class="cf-sp"></span>' +
    '<span style="display:flex;gap:6px;flex-wrap:wrap"><button class="cf-btn sm y" data-x="excel" type="button">' + ic('file', 13) + ' Excel</button><button class="cf-btn sm p" data-x="print" type="button">' + ic('eye', 13) + ' Show / Print</button><button class="cf-btn sm r" data-x="pdf" type="button">' + ic('file', 13) + ' PDF</button></span></div>' +
    '<div id="ag_b"></div><div id="ag_r"></div>';
  $('ag_f1').value = kind; $('ag_go').onclick = run; onEnter(['ag_f2'], run);
  $('ag_f1').onchange = function () { W.go('aging', this.value); };
  $('ag_f3').onchange = run;
  $('ag_f4').onchange = function () { S.head = this.value; run(); };          // v15t: one head (OLD BAD DEBTS, NEW BAD DEBTS, Customers ...) or all
  wireX(m, function () {
    var d = S.d; if (!d) return null; var out = [[company(), 'Balance Sheet for Recovery', 'Till date', dmY(d.to), 'Type', KINDS[kind][1]], ['Group', 'Account name', 'Invoice no', 'Invoice date', 'Credit days', 'Days age', 'Balance', 'Due total']];
    var lastH = null;
    d.parties.forEach(function (p) {
      if (lastH !== null && lastH !== p.head_id) { var h0 = (d.heads || []).filter(function (h) { return h.id === lastH; })[0]; if (h0 && !d.head) out.push([h0.name + ' TOTAL', '', h0.count, '', '', '', h0.balance, h0.due]); }
      lastH = p.head_id;
      if (p.ledger_diff) out.push([p.head, p.name, 'LEDGER', '', '', '', p.ledger_diff, '']);
      p.bills.forEach(function (b) { out.push([p.head, p.name, b.number, dmY(b.date), b.credit_days, b.days_age, b.balance, b.due || '']); });
      if (p.advance) out.push([p.head, p.name, 'ADVANCE', '', '', '', -p.advance, '']);
      out.push([p.head, p.name + ' total', p.count, '', '', '', p.balance, p.due]);
    });
    if (lastH !== null && !d.head) { var h1 = (d.heads || []).filter(function (h) { return h.id === lastH; })[0]; if (h1) out.push([h1.name + ' TOTAL', '', h1.count, '', '', '', h1.balance, h1.due]); }
    out.push(['Grand total', '', d.totals.count, '', '', '', d.totals.balance, d.totals.due]);
    return {name: 'aging_' + kind + '_' + d.to + '.csv', rows: out};
  });
  function paper(inner) {
    return '<div class="cf-paper" id="ag_p"><h1>' + esc(company().toUpperCase()) + '</h1><div class="ad">' + esc([me().address, me().phone ? 'Cell: ' + me().phone : ''].filter(Boolean).join(' · ')) + '</div><h2>Balance Sheet for Recovery</h2>' +
      '<div class="mt">Till Date :<b>' + dmY(S.to) + '</b> &nbsp;&nbsp;&nbsp;&nbsp; Ac Type :<b>' + esc(KINDS[kind][1]) + '</b>' + (S.head && S.d ? ' &nbsp;&nbsp;&nbsp;&nbsp; Group :<b>' + esc(((S.d.heads || []).filter(function (h) { return String(h.id) === String(S.head); })[0] || {}).name || '') + '</b>' : '') +
      (S.over ? ' &nbsp;&nbsp; <b>(overdue bills only)</b>' : '') + '</div>' + inner + '</div>';
  }
  var HEAD = '<table><thead><tr><th>' + (kind === 'customer' ? 'Customer Name' : 'Account Name') + '</th><th>Invoice No</th><th>Invoice Date</th><th>Credit Days</th><th>Days Age</th><th>Balance</th><th>Due Total</th></tr></thead>';
  $('ag_r').innerHTML = paper(HEAD + '<tbody><tr><td colspan="7" class="c" style="color:#666;padding:14px!important">Choose the head and press Generate</td></tr></tbody></table>');
  async function run() {
    S.to = $('ag_f2').value || today(); S.over = $('ag_f3').checked;
    try { S.d = await busy(get('/api/cfm/aging?kind=' + kind + '&to=' + S.to + (S.over ? '&overdue=1' : '') + (S.head ? '&head=' + enc(S.head) : ''))); draw(); }
    catch (e) { if (!e.stale) $('ag_r').innerHTML = errHtml(e); }
  }
  function draw() {
    var d = S.d, B = d.buckets, t = d.totals;
    $('ag_b').innerHTML = cards([{c: 'y', i: 'coins', l: 'Total Balance', id: 'ag_c1', v: rs(t.balance)}, {c: 'r', i: 'alert', l: 'Due Total (late)', id: 'ag_c2', v: rs(t.due)}, {c: 'b', i: 'receipt', l: 'Open Bills', id: 'ag_c3', v: num(t.count)}, {c: 'p', i: 'users', l: 'Parties', id: 'ag_c4', v: num(d.parties.length)}]) +
      '<div class="cf-actions" style="justify-content:flex-start;gap:6px;margin-top:-2px">' + [['Not due', B.not_due, 'g'], ['1-30 days late', B.d1_30, 'y'], ['31-60', B.d31_60, 'y'], ['61-90', B.d61_90, 'r'], ['Over 90', B.d90_plus, 'r']].map(function (x) {
        return '<span class="cf-badge ' + x[2] + '">' + x[0] + ': ' + rs(x[1]) + '</span>'; }).join('') + (t.advance ? '<span class="cf-badge b">Advances: ' + rs(t.advance) + '</span>' : '') + '</div>';
    // v15t: the groups (heads) in the select, a summary of every group, then each group as its own section and each party in its own box
    var sel = $('ag_f4');
    if (sel) {
      sel.innerHTML = '<option value="">All groups (alag alag hisse)</option>' + (d.heads || []).map(function (h) {
        return '<option value="' + h.id + '">' + esc(h.name) + ' - ' + h.parties + ' parties - Rs ' + num(h.balance) + '</option>'; }).join('');
      sel.value = String(S.head || '');
    }
    var cols = '<tr><th style="width:19%">Invoice No</th><th style="width:15%">Invoice Date</th><th style="width:11%">Credit Days</th><th style="width:11%">Days Age</th><th style="width:22%">Balance</th><th style="width:22%">Due Total</th></tr>';
    function box(p) {
      var rows = [];
      if (p.ledger_diff) rows.push('<td class="c">LEDGER</td><td></td><td class="c">0</td><td></td><td class="n' + (p.ledger_diff < 0 ? ' neg' : '') + '">' + num(p.ledger_diff) + '</td><td class="n"></td>');
      p.bills.forEach(function (b) {
        rows.push('<td class="c">' + esc(b.number) + '</td><td class="c">' + dmY(b.date) + '</td><td class="c">' + b.credit_days + '</td><td class="c' + (b.days_late ? ' lt' : '') + '">' + b.days_age + '</td><td class="n">' + num(b.balance) + '</td><td class="n">' + (b.due ? num(b.due) : '') + '</td>');
      });
      if (p.advance) rows.push('<td class="c">ADVANCE</td><td></td><td class="c">0</td><td></td><td class="n neg">-' + num(p.advance) + '</td><td class="n"></td>');
      return '<div class="ag-box"><div class="ag-ph"><span class="ag-pn" ' + stmtLink({t: 'p', id: p.party_id}) + '>' + esc(p.name) + '</span>' +
        '<small>' + esc([p.city, p.phone].filter(Boolean).join(' \u00b7 ')) + '</small><span class="ag-sp"></span>' +
        '<span class="ag-amt">Balance <b' + (p.balance < 0 ? ' class="neg"' : '') + '>' + num(p.balance) + '</b></span>' + (p.due ? '<span class="ag-amt due">Due <b>' + num(p.due) + '</b></span>' : '') + '</div>' +
        '<table>' + cols + rows.map(function (r) { return '<tr>' + r + '</tr>'; }).join('') +
        '<tr class="st"><td colspan="4">Total &ndash; ' + esc(p.name) + ' (' + p.count + ' bill' + (p.count === 1 ? '' : 's') + ')</td><td class="n' + (p.balance < 0 ? ' neg' : '') + '">' + num(p.balance) + '</td><td class="n">' + num(p.due) + '</td></tr></table></div>';
    }
    if (!d.heads) { d.heads = [{id: 0, name: KINDS[kind][1], parties: d.parties.length, count: t.count, balance: t.balance, due: t.due}]; d.parties.forEach(function (p) { p.head_id = 0; }); }   // an older server sends no groups: one section
    var heads = (d.heads || []).filter(function (h) { return !d.head || h.id === d.head; });
    var sum = (d.heads || []).length > 1 && !d.head ? '<table class="ag-sum"><tr><th>Group</th><th>Parties</th><th>Open bills</th><th>Balance</th><th>Due Total</th></tr>' +
      d.heads.map(function (h) { return '<tr><td><a class="ag-hl" data-h="' + h.id + '">' + esc(h.name) + '</a></td><td class="c">' + h.parties + '</td><td class="c">' + h.count + '</td><td class="n">' + num(h.balance) + '</td><td class="n">' + num(h.due) + '</td></tr>'; }).join('') +
      '<tr class="gt"><td>TOTAL</td><td class="c">' + d.parties.length + '</td><td class="c">' + t.count + '</td><td class="n">' + num(t.balance) + '</td><td class="n">' + num(t.due) + '</td></tr></table>' : '';
    var body = heads.map(function (h) {
      var ps = d.parties.filter(function (p) { return p.head_id === h.id; }); if (!ps.length) return '';
      return '<div class="ag-sec"><div class="ag-sh">' + esc(h.name) + ' <span>' + ps.length + ' parties &middot; Balance Rs ' + num(h.balance) + ' &middot; Due Rs ' + num(h.due) + '</span></div>' +
        ps.map(box).join('') +
        '<div class="ag-st">' + esc(h.name) + ' TOTAL <span>Balance Rs ' + num(h.balance) + ' &middot; Due Rs ' + num(h.due) + '</span></div></div>';
    }).join('');
    $('ag_r').innerHTML = paper(sum + (body || '<p class="c" style="color:#666;padding:14px">No open bills on this date.</p>') +
      (d.parties.length ? '<table><tr class="gt"><td>GRAND TOTAL' + (d.head ? ' (' + esc((heads[0] || {}).name || '') + ')' : '') + ' &ndash; ' + d.parties.length + ' parties, ' + t.count + ' bills</td><td class="n">Balance ' + num(t.balance) + '</td><td class="n">Due ' + num(t.due) + '</td></tr></table>' : '') +
      '<p style="color:#555;font-size:11.5px;margin:10px 0 0">Days age is counted from the bill date. A bill is late (red) when its credit days are over; its amount then shows in Due Total. Payments go first to the bills they were put against, the rest pays the oldest bills.</p>');
    $('ag_r').querySelectorAll('.ag-hl').forEach(function (a) { a.onclick = function () { S.head = a.getAttribute('data-h'); run(); }; });
    wireStmt($('ag_r'));
  }
  if (S.d && S.d.kind === kind) draw(); else await run();
}

/* ================= FINANCIAL REPORTS: trial balance, P&L, balance sheet ================= */
async function scrFin(type) {
  var S = CF.st.fn = CF.st.fn || {from: mstart(), to: today(), open: {}};
  S.type = type || S.type || 'tb';
  var names = {tb: 'Trial Balance', pl: 'Profit & Loss', bs: 'Balance Sheet'};
  setTitle(names[S.type], true);
  var m = main();
  m.innerHTML = '<div class="cf-filter"><label>From Date<input type="date" id="fn_f1" value="' + S.from + '"></label><label>To Date<input type="date" id="fn_f2" value="' + S.to + '"></label>' +
    '<label>Report Type<select id="fn_f3"><option value="tb">Trial Balance</option><option value="pl">Profit &amp; Loss</option><option value="bs">Balance Sheet</option></select></label>' +
    '<button class="cf-btn y" id="fn_go" type="button" style="flex:1 1 220px">' + ic('chart') + ' Generate</button></div><div id="fn_r">' + empty() + '</div>';
  $('fn_f3').value = S.type; $('fn_go').onclick = run; onEnter(['fn_f1', 'fn_f2'], run);
  $('fn_f3').onchange = function () { S.type = this.value; setTitle(names[S.type], true); run(); };
  function hdr(title, sub, badges, extra) {
    return '<div class="cf-hd"><div><div class="t">' + esc(title) + '</div><div class="p">' + sub + '</div></div>' + badges + '<span class="sp"></span><span style="display:flex;gap:6px;flex-wrap:wrap">' + (extra || '') +
      '<button class="cf-btn sm y" data-x="excel" type="button">' + ic('file', 13) + ' Excel</button><button class="cf-btn sm p" data-x="print" type="button">' + ic('eye', 13) + ' Show / Print</button><button class="cf-btn sm y" data-x="pdf" type="button">' + ic('file', 13) + ' PDF</button></span></div>';
  }
  async function run() {
    S.from = $('fn_f1').value || mstart(); S.to = $('fn_f2').value || today();
    try {
      if (S.type === 'tb') { S.tb = await busy(get('/api/cfm/tb?to=' + S.to)); drawTB(); }
      else if (S.type === 'pl') { S.pl = await busy(get('/api/profit-loss?from=' + S.from + '&to=' + S.to)); drawPL(); }
      else { S.bs = await busy(get('/api/balance-sheet?to=' + S.to)); drawBS(); }
    } catch (e) { if (!e.stale) $('fn_r').innerHTML = errHtml(e); }
  }
  function drawTB() {
    var t = S.tb, all = t.groups.every(function (g) { return S.open[g.code]; });
    var diff = t.difference, badges = '<span class="cf-badge g">DEBIT &nbsp;<b>' + rs(t.total_debit) + '</b></span><span class="cf-badge r">CREDIT &nbsp;<b>' + rs(t.total_credit) + '</b></span><span class="cf-badge b">DIFF &nbsp;<b>' + rs(Math.abs(diff)) + (diff ? (diff > 0 ? ' DR' : ' CR') : '') + '</b></span>';
    var body = t.groups.map(function (g) {
      var op = !!S.open[g.code];
      return '<tr class="cf-grp" data-g="' + esc(g.code) + '"><td colspan="3"><span style="color:var(--cf-y);display:inline-block;width:14px">' + (op ? '&#9662;' : '&#9656;') + '</span> ' + esc(g.name) + ' <span class="cf-badge" style="margin-left:6px">' + g.rows.length + '</span></td><td class="n cf-g">' + dash(g.debit) + '</td><td class="n cf-r">' + dash(g.credit) + '</td></tr>' +
        (op ? g.rows.map(function (r) { return '<tr><td><span class="cf-code">' + esc(r.code) + '</span></td><td class="l"><span class="cf-party" ' + stmtLink(r.party_id ? {t: 'p', id: r.party_id} : {t: 'a', id: r.account_id}) + '>' + esc(r.name) + '</span></td><td>' + esc(r.city || '-') + '</td><td class="n cf-g">' + dash(r.debit) + '</td><td class="n cf-r">' + dash(r.credit) + '</td></tr>'; }).join('') +
          '<tr class="cf-sub"><td colspan="3" class="l">' + esc(g.name) + ' Total</td><td class="n">' + dash(g.debit) + '</td><td class="n">' + dash(g.credit) + '</td></tr>' : '');
    }).join('');
    $('fn_r').innerHTML = '<div class="cf-panel">' + hdr('Detailed Trial Balance', 'As on ' + dmY(t.to) + ' &middot; balances of every account on that date', badges, '<button class="cf-btn sm ' + (all ? 'o' : 'y') + '" id="fn_ex" type="button">' + ic('expand', 13) + ' ' + (all ? 'Collapse' : 'Expand') + '</button>') +
      '<div class="cf-tw tall" id="fn_t"><table class="cf-t"><thead><tr><th style="width:130px">A/C No</th><th class="l">Party / Account Name</th><th>Town</th><th class="n">Debit</th><th class="n">Credit</th></tr></thead><tbody>' + body +
      '</tbody><tfoot><tr><td colspan="3" style="text-align:center">GRAND TOTAL</td><td class="n cf-g">' + rs(t.total_debit) + '</td><td class="n cf-r">' + rs(t.total_credit) + '</td></tr></tfoot></table></div></div>' +
      (t.balanced ? '' : '<div class="msg e">The trial balance does not agree. Run Smart audit or tell the accountant.</div>');
    $('fn_ex').onclick = function () { t.groups.forEach(function (g) { S.open[g.code] = !all; }); drawTB(); };
    $('fn_t').addEventListener('click', function (e) { var g = e.target.closest('tr.cf-grp'); if (g && !e.target.closest('[data-st]')) { var k = g.getAttribute('data-g'); S.open[k] = !S.open[k]; drawTB(); } });
    wireStmt($('fn_t'));
    wireX($('fn_r'), function () { var out = [['Trial balance as on', dmY(t.to)], ['Head', 'A/C No', 'Account', 'Town', 'Debit', 'Credit']]; t.groups.forEach(function (g) { g.rows.forEach(function (r) { out.push([g.name, r.code, r.name, r.city, r.debit || '', r.credit || '']); }); out.push([g.name + ' total', '', '', '', g.debit, g.credit]); }); out.push(['Grand total', '', '', '', t.total_debit, t.total_credit]); return {name: 'trial_balance_' + t.to + '.csv', rows: out}; });
  }
  function sec(title, rows, total, cls) {
    return '<div class="cf-panel" style="margin-bottom:10px"><div class="cf-ph"><span class="t">' + esc(title) + '</span><span class="cf-badge ' + cls + '">' + rs(total) + '</span></div><div class="cf-tw" style="max-height:none"><table class="cf-t"><thead><tr><th class="l">Account</th><th class="n">Amount (Rs)</th></tr></thead><tbody>' +
      (rows.length ? rows.map(function (r) { return '<tr><td class="l">' + esc(r.name) + '</td><td class="n">' + num(r.amount) + '</td></tr>'; }).join('') : '<tr><td colspan="2" class="cf-m">Nothing in this period</td></tr>') +
      '</tbody><tfoot><tr><td class="l">Total ' + esc(title.toLowerCase()) + '</td><td class="n">' + rs(total) + '</td></tr></tfoot></table></div></div>';
  }
  function drawPL() {
    var p = S.pl, np = p.net_profit;
    $('fn_r').innerHTML = '<div class="cf-panel" style="margin-bottom:12px">' + hdr('Profit & Loss', dmy(S.from) + ' to ' + dmY(S.to), '<span class="cf-badge ' + (np >= 0 ? 'g' : 'r') + '">' + (np >= 0 ? 'NET PROFIT' : 'NET LOSS') + ' &nbsp;<b>' + rs(Math.abs(np)) + '</b></span>') + '</div>' +
      cards([{c: 'g', i: 'down', l: 'Income', id: 'pl1', v: rs(p.total_income)}, {c: 'r', i: 'up', l: 'Expenses', id: 'pl2', v: rs(p.total_expenses)}, {c: np >= 0 ? 'y' : 'r', i: 'coins', l: np >= 0 ? 'Net Profit' : 'Net Loss', id: 'pl3', v: rs(Math.abs(np))}]) +
      sec('Income', p.income, p.total_income, 'g') + sec('Expenses', p.expenses, p.total_expenses, 'r');
    wireX($('fn_r'), function () { return {name: 'profit_loss_' + S.from + '_' + S.to + '.csv', rows: [['Section', 'Account', 'Amount']].concat(p.income.map(function (r) { return ['Income', r.name, r.amount]; }), p.expenses.map(function (r) { return ['Expenses', r.name, r.amount]; }), [['', 'Net profit', np]])}; });
  }
  function drawBS() {
    var b = S.bs;
    $('fn_r').innerHTML = '<div class="cf-panel" style="margin-bottom:12px">' + hdr('Balance Sheet', 'As on ' + dmY(S.to), '<span class="cf-badge ' + (b.balanced ? 'g' : 'r') + '">' + (b.balanced ? 'Assets = Liabilities + Equity' : 'NOT BALANCED') + '</span>') + '</div>' +
      cards([{c: 'b', i: 'box', l: 'Assets', id: 'bs1', v: rs(b.total_assets)}, {c: 'r', i: 'receipt', l: 'Liabilities', id: 'bs2', v: rs(b.total_liabilities)}, {c: 'y', i: 'users', l: 'Equity', id: 'bs3', v: rs(b.total_equity)}]) +
      sec('Assets', b.assets, b.total_assets, 'b') + sec('Liabilities', b.liabilities, b.total_liabilities, 'r') + sec('Equity', b.equity, b.total_equity, 'y');
    wireX($('fn_r'), function () { return {name: 'balance_sheet_' + S.to + '.csv', rows: [['Section', 'Account', 'Amount']].concat(b.assets.map(function (r) { return ['Assets', r.name, r.amount]; }), b.liabilities.map(function (r) { return ['Liabilities', r.name, r.amount]; }), b.equity.map(function (r) { return ['Equity', r.name, r.amount]; }))}; });
  }
  await run();
}

/* ================= PURCHASE LIST / SALE INVOICES ================= */
function itemKey(it) { return ((it.name || '') + ' ' + (it.brand || '')).trim() + (it.weight_kg ? ' ' + it.weight_kg + ' kg' : ''); }
async function scrInvoices(T) {
  await masters(true);
  var P = T === 'PI', S = CF.st['iv' + T] = CF.st['iv' + T] || {from: mstart(), to: today(), no: '', o: null, item: '', voids: false};
  setTitle(P ? 'Purchase Invoices' : 'Sale Invoices', true);
  var m = main(), items = (W.ITEMS || []).filter(function (i) { return i.active !== 0; });
  m.innerHTML = banner(P ? 'Purchase Invoices' : 'Sale Invoices', P ? 'bag' : 'cart') +
    '<div class="cf-actions">' + (can('post') ? (P ? '<button class="cf-btn y" data-go="doc:PI" type="button">' + ic('plus') + ' New Entry</button><button class="cf-btn r" data-go="doc:PR" type="button">' + ic('minus') + ' Purchase Return</button>'
      : '<button class="cf-btn g" data-go="doc:SI" type="button">' + ic('plus') + ' New Cash Sale</button><button class="cf-btn b" data-go="doc:SI:credit" type="button">' + ic('plus') + ' New Credit Sale</button><button class="cf-btn t" data-go="doc:DC" type="button">' + ic('truck') + ' Delivery Chalan</button><button class="cf-btn r" data-go="doc:SR" type="button">' + ic('minus') + ' Sale Return</button>') : '') + '</div>' +
    cards(P ? [{c: 'c', i: 'box', l: 'Items', id: 'iv_c1'}, {c: 'p', i: 'list', l: 'Entries', id: 'iv_c2'}, {c: 'g', i: 'scale', l: 'Total bags / kg', id: 'iv_c3'}, {c: 'y', i: 'coins', l: 'Total Amount', id: 'iv_c4'}]
      : [{c: 'p', i: 'list', l: 'Invoices', id: 'iv_c1'}, {c: 'y', i: 'coins', l: 'Total Sale', id: 'iv_c2'}, {c: 'g', i: 'wallet', l: 'Received at Bill', id: 'iv_c3'}, {c: 'b', i: 'clock', l: 'On Credit', id: 'iv_c4'}]) +
    '<div class="cf-filter"><label>Start Date<input type="date" id="iv_f1" value="' + S.from + '"></label><label>End Date<input type="date" id="iv_f2" value="' + S.to + '"></label>' +
    '<label>Invoice No<input id="iv_f3" placeholder="' + (P ? 'PI-0001' : 'SI-0001') + '" value="' + esc(S.no) + '"></label><label class="w2">' + (P ? 'Supplier' : 'Customer / Party') + pkHtml('iv_f4', 'Search party...') + '</label>' +
    '<label>By Item<select id="iv_f5"><option value="">All items</option>' + items.map(function (i) { var k = itemKey(i); return '<option value="' + esc(k) + '">' + esc(k) + '</option>'; }).join('') + '</select></label>' +
    '<label class="chk"><input type="checkbox" id="iv_f6"' + (S.voids ? ' checked' : '') + '> Deleted too</label><button class="cf-btn y" id="iv_go" type="button">' + ic('filter') + ' Generate</button></div>' +
    panel(P ? 'Purchase entries' : 'Sale invoices', 'list', 'iv_t');
  $('iv_f5').value = S.item;
  var pk = picker($('iv_f4'), {value: S.o, accounts: false, kinds: P ? ['supplier'] : ['customer'], onPick: function () { load(); }, onClear: function () { load(); }});
  m.querySelectorAll('[data-go]').forEach(function (b) { b.onclick = function () { var g = b.getAttribute('data-go').split(':'); W.go(g[0], g[1]); if (g[2] === 'credit') setTimeout(function () { var p = $('dp'); if (p) p.focus(); }, 300); }; });
  $('iv_go').onclick = load; $('iv_f3').addEventListener('input', draw); $('iv_f5').onchange = draw; $('iv_f6').onchange = draw; onEnter(['iv_f1', 'iv_f2'], load);
  $('iv_t').addEventListener('click', function (e) {
    var b = e.target.closest('[data-act]'), v = e.target.closest('.cf-vno'); var id = b ? +b.getAttribute('data-id') : v ? +v.getAttribute('data-v') : 0; if (!id) return;
    var r = (S.d || []).filter(function (x) { return x.id === id; })[0]; var act = b ? b.getAttribute('data-act') : 'view';
    if (act === 'view') viewDoc('invoice', id, (P ? 'Purchase ' : 'Sale ') + (r ? r.number : ''));
    else if (act === 'print') printDoc('invoice', id);
    else if (act === 'del' && r) delInvoice(r, load);
  });
  wireStmt($('iv_t'));
  wireX(m, function () {
    var rows = S.rows || []; if (!rows.length) return null;
    return {name: (P ? 'purchases_' : 'sales_') + S.from + '_' + S.to + '.csv', rows: [['Date', 'Number', 'Party', 'Items', 'Bags/qty', 'Kg', 'Gross', 'Discount', 'Net', 'Paid', 'Credit days', 'Due date', 'Status']].concat(rows.map(function (r) {
      return [dmY(r.date), r.number, r.party, r.items.join(' + '), r.qty, r.kg, r.subtotal, r.discount, r.total, r.paid, r.credit_days, dmY(r.due_date), r.status === 'void' ? 'Deleted' : 'Confirmed']; }))};
  });
  async function load() {
    S.from = $('iv_f1').value || mstart(); S.to = $('iv_f2').value || today(); S.o = pk.val();
    try { S.d = await busy(get('/api/cfm/invoices?type=' + T + '&deleted=1&from=' + S.from + '&to=' + S.to + (S.o ? '&party_id=' + S.o.id : ''))); draw(); }
    catch (e) { if (!e.stale) { $('iv_t').innerHTML = errHtml(e); setv('iv_t_n', '0 rows'); } }
  }
  function draw() {
    if (!S.d) return; S.no = $('iv_f3').value; S.item = $('iv_f5').value; S.voids = $('iv_f6').checked;
    var q = low(S.no).trim();
    var rows = S.rows = S.d.filter(function (r) { return (S.voids || r.status !== 'void') && (!q || low(r.number).indexOf(q) >= 0) && (!S.item || r.items.indexOf(S.item) >= 0); });
    var live = rows.filter(function (r) { return r.status !== 'void'; }), its = {};
    live.forEach(function (r) { r.items.forEach(function (i) { its[i] = 1; }); });
    var tq = sum(live, function (r) { return r.qty; }), tk = sum(live, function (r) { return r.kg; }), tt = sum(live, function (r) { return r.total; }), tp = sum(live, function (r) { return r.paid; });
    if (P) { setv('iv_c1', num(Object.keys(its).length)); setv('iv_c2', num(live.length)); setv('iv_c3', num(tq) + ' / ' + num(tk) + ' kg'); setv('iv_c4', rs(tt)); }
    else { setv('iv_c1', num(live.length)); setv('iv_c2', rs(tt)); setv('iv_c3', rs(tp)); setv('iv_c4', rs(tt - tp)); }
    setv('iv_t_n', rows.length + ' rows'); pager(rows.length, drawRows); drawRows();
  }
  function drawRows() {
    var rows = S.rows, ch = can('void');
    if (!rows.length) { $('iv_t').innerHTML = empty('No invoices', 'Nothing matches these filters.'); return; }
    var live = rows.filter(function (r) { return r.status !== 'void'; });
    $('iv_t').innerHTML = '<table class="cf-t"><thead><tr><th>Date</th><th>' + (P ? 'Voucher' : 'Invoice #') + '</th><th class="l">' + (P ? 'Supplier' : 'Party') + '</th><th class="l">Item</th><th class="n">Bags</th><th class="n">Kg</th><th class="n">Gross</th><th class="n">Disc</th><th class="n">Net</th><th class="n">Paid</th><th>Cr.D</th><th>Due</th><th>Status</th><th>Action</th></tr></thead><tbody>' +
      pageRows(rows).map(function (r) {
        var dl = r.status !== 'void' && r.due_date && r.due_date < today() && r.total > r.paid;
        return '<tr class="' + (r.status === 'void' ? 'cf-void' : '') + '"><td>' + dmy(r.date) + '</td><td><span class="cf-vno" data-v="' + r.id + '">' + esc(r.number) + '</span></td>' +
          '<td class="l">' + (r.party_id ? '<span class="cf-party" ' + stmtLink({t: 'p', id: r.party_id}) + '>' + esc(r.party) + '</span>' : esc(r.party)) + (r.city ? '<span class="cf-mini">' + esc(r.city) + '</span>' : '') + '</td>' +
          '<td class="l">' + esc(r.items.slice(0, 2).join(', ')) + (r.items.length > 2 ? ' <span class="cf-m">+' + (r.items.length - 2) + '</span>' : '') + '</td><td class="n">' + num(r.qty) + '</td><td class="n">' + num(r.kg) + '</td>' +
          '<td class="n">' + num(r.subtotal) + '</td><td class="n">' + dash(r.discount) + '</td><td class="n cf-yv"><b>' + num(r.total) + '</b></td><td class="n cf-g">' + dash(r.paid) + '</td><td>' + (r.credit_days || 0) + '</td>' +
          '<td' + (dl ? ' class="cf-r"' : '') + '>' + dmy(r.due_date) + '</td><td>' + stBadge(r.status) + '</td><td><div class="cf-acts">' + abtn('view', r.id, 'p', 'eye', 'View') + abtn('print', r.id, 'k', 'print', 'Print') +
          (ch && r.status !== 'void' ? abtn('del', r.id, 'r', 'trash', 'Delete') : '') + '</div></td></tr>';
      }).join('') + '</tbody><tfoot><tr><td colspan="4" class="n">TOTAL (not deleted):</td><td class="n">' + num(sum(live, function (r) { return r.qty; })) + '</td><td class="n">' + num(sum(live, function (r) { return r.kg; })) + '</td><td class="n">' + num(sum(live, function (r) { return r.subtotal; })) + '</td><td class="n">' + num(sum(live, function (r) { return r.discount; })) + '</td><td class="n">' + rs(sum(live, function (r) { return r.total; })) + '</td><td class="n">' + num(sum(live, function (r) { return r.paid; })) + '</td><td colspan="4"></td></tr></tfoot></table>';
  }
  await load();
}
async function delInvoice(r, after) {
  var ok = await ask('Delete ' + r.number + '?', 'The bill is cancelled: stock and accounts are reversed with a reversing entry. Tick "Deleted too" to see it in the list, marked Deleted.', 'Delete', true);
  if (!ok) return;
  try { await send('/api/invoices/' + r.id + '/void'); toast(r.number + ' deleted (reversed).', 'ok'); }
  catch (e) { if (e.pending) toast(e.message, 'ok'); else { toast(e.message, 'e'); return; } }
  if (after) after();
}

/* ================= SALE LEDGER / PURCHASE LEDGER (item by item) ================= */
async function scrRegister(T) {
  await masters(true);
  var P = T === 'PI', S = CF.st['rg' + T] = CF.st['rg' + T] || {from: mstart(), to: today(), o: null, brand: '', item: '', no: '', ret: false};
  var title = P ? 'Purchase Ledger' : 'Sale Ledger'; setTitle(title, true);
  var items = (W.ITEMS || []), brands = {}; items.forEach(function (i) { if (i.brand) brands[i.brand] = 1; });
  var m = main();
  m.innerHTML = banner(title, P ? 'bag' : 'cart', {left: true, extra: '<button class="cf-btn sm o" id="rg_ret" type="button">' + ic('refresh', 13) + ' ' + (S.ret ? 'Hide returns' : (P ? 'Purchase returns too' : 'Sale returns too')) + '</button>'}) +
    '<div class="cf-filter"><label>From Date<input type="date" id="rg_f1" value="' + S.from + '"></label><label>To Date<input type="date" id="rg_f2" value="' + S.to + '"></label>' +
    '<label class="w2">' + (P ? 'Supplier' : 'Customer') + pkHtml('rg_f3', 'All ' + (P ? 'suppliers' : 'customers')) + '</label>' +
    '<label>Brand<select id="rg_f4"><option value="">All brands</option>' + Object.keys(brands).sort().map(function (b) { return '<option>' + esc(b) + '</option>'; }).join('') + '</select></label>' +
    '<label>Product<select id="rg_f5"><option value="">All products</option>' + items.map(function (i) { return '<option value="' + i.id + '">' + esc(i.label || itemKey(i)) + '</option>'; }).join('') + '</select></label>' +
    '<label>Invoice / Ref<input id="rg_f6" placeholder="Search invoice" value="' + esc(S.no) + '"></label>' +
    '<button class="cf-btn y" id="rg_go" type="button">' + ic('filter') + ' Apply</button><button class="cf-btn k" id="rg_rs" type="button">' + ic('refresh') + ' Reset</button></div>' +
    '<div class="cf-panel"><div class="cf-ph"><span class="t">' + ic('list', 16) + ' Total ' + (P ? 'purchase' : 'sale') + ' records found: <span id="rg_n">&hellip;</span></span><span id="rg_tt"></span></div><div class="cf-tw" id="rg_t"></div></div>';
  $('rg_f4').value = S.brand; $('rg_f5').value = S.item;
  var pk = picker($('rg_f3'), {value: S.o, accounts: false, kinds: P ? ['supplier'] : ['customer']});
  $('rg_go').onclick = load; onEnter(['rg_f1', 'rg_f2', 'rg_f6'], load);
  $('rg_rs').onclick = function () { CF.st['rg' + T] = null; scrRegister(T); };
  $('rg_ret').onclick = function () { S.ret = !S.ret; scrRegister(T); };
  $('rg_t').addEventListener('click', function (e) { var b = e.target.closest('[data-act]'), v = e.target.closest('.cf-vno'); var id = b ? +b.getAttribute('data-id') : v ? +v.getAttribute('data-v') : 0; if (id) viewDoc('invoice', id, 'Invoice ' + (v ? v.textContent : '')); });
  wireStmt($('rg_t'));
  wireX(m, function () {
    var rows = S.d || []; if (!rows.length) return null;
    return {name: (P ? 'purchase_ledger_' : 'sale_ledger_') + S.from + '_' + S.to + '.csv', rows: [['Date', 'Type', 'Invoice', 'Party', 'Brand', 'Product', 'Qty', 'Unit', 'Kg', 'Rate', 'Amount', 'Status']].concat(rows.map(function (r) {
      return [dmY(r.date), r.type, r.number, r.party, r.brand, r.item, r.qty, r.unit, r.kg, r.rate, r.amount, r.status === 'void' ? 'Deleted' : 'Confirmed']; }))};
  });
  async function load() {
    S.from = $('rg_f1').value || mstart(); S.to = $('rg_f2').value || today(); S.o = pk.val(); S.brand = $('rg_f4').value; S.item = $('rg_f5').value; S.no = $('rg_f6').value.trim();
    var types = P ? (S.ret ? 'PI,PR' : 'PI') : (S.ret ? 'SI,SR' : 'SI');
    try {
      S.d = await busy(get('/api/cfm/invoice-lines?type=' + types + '&from=' + S.from + '&to=' + S.to + (S.o ? '&party_id=' + S.o.id : '') + (S.item ? '&item_id=' + S.item : '') + (S.brand ? '&brand=' + enc(S.brand) : '') + (S.no ? '&number=' + enc(S.no) : '')));
      draw();
    } catch (e) { if (!e.stale) $('rg_t').innerHTML = errHtml(e); }
  }
  function draw() {
    var rows = S.d, live = rows.filter(function (r) { return r.status !== 'void'; });
    var sg = function (r) { return (r.type === 'SR' || r.type === 'PR') ? -1 : 1; };
    $('rg_n').textContent = rows.length;
    $('rg_tt').innerHTML = '<span class="cf-badge">Qty ' + num(sum(live, function (r) { return sg(r) * r.qty; })) + '</span> <span class="cf-badge">Kg ' + num(sum(live, function (r) { return sg(r) * r.kg; })) + '</span> <span class="cf-badge y">' + rs(sum(live, function (r) { return sg(r) * r.amount; })) + '</span>';
    pager(rows.length, drawRows); drawRows();
  }
  function drawRows() {
    var rows = S.d;
    if (!rows.length) { $('rg_t').innerHTML = empty('No records', 'Nothing matches these filters.'); return; }
    $('rg_t').innerHTML = '<table class="cf-t"><thead><tr><th>Date</th><th class="l">' + (P ? 'Supplier' : 'Customer') + '</th><th>Brand</th><th class="l">Product</th><th class="n">Qty</th><th class="n">Kg</th><th class="n">Rate</th><th class="n">Total (Rs)</th><th>Invoice / Ref</th><th>Actions</th></tr></thead><tbody>' +
      pageRows(rows).map(function (r) {
        var ret = r.type === 'SR' || r.type === 'PR';
        return '<tr class="' + (r.status === 'void' ? 'cf-void' : '') + '"><td>' + dmy(r.date) + '</td><td class="l">' + (r.party_id ? '<span class="cf-ps l"><span class="cf-code">' + esc((M.acc[(M.party[r.party_id] || {}).account_id] || {}).code || '---') + '</span><span class="cf-party" ' + stmtLink({t: 'p', id: r.party_id}) + '>' + esc(r.party) + '</span></span>' : esc(r.party)) + '</td>' +
          '<td>' + esc(r.brand || '-') + '</td><td class="l"><span class="cf-party" style="cursor:default">' + esc(r.item + (r.weight_kg ? ' ' + r.weight_kg + ' Kg' : '')) + '</span>' + (ret ? ' <span class="cf-st rev">Return</span>' : '') + '</td>' +
          '<td class="n">' + num(r.qty) + ' ' + esc(r.unit === 'bag' ? (r.qty === 1 ? 'Bag' : 'Bags') : r.unit) + '</td><td class="n">' + num(r.kg) + '</td><td class="n">' + num(r.rate) + '</td><td class="n ' + (ret ? 'cf-r' : 'cf-yv') + '"><b>' + (ret ? '-' : '') + num(r.amount) + '</b></td>' +
          '<td><span class="cf-vno" data-v="' + r.invoice_id + '">' + esc(r.number) + '</span></td><td>' + abtn('view', r.invoice_id, 'b', 'eye', '') + '</td></tr>';
      }).join('') + '</tbody></table>';
  }
  await load();
}

/* ================= ITEM LEDGER (Material Ledger) ================= */
async function scrItemLedger(arg) {
  await masters(true);
  var cat = (arg === 'Goods' || arg === 'Bardana' || arg === 'Material') ? arg : null;
  var S = CF.st.il = CF.st.il || {from: mstart(), to: today(), item: ''};
  if (arg && /^\d+$/.test(String(arg))) S.item = String(arg);
  var title = cat === 'Bardana' ? 'Bardana Ledger' : 'Item Ledger'; setTitle(title, true);
  var items = (W.ITEMS || []).filter(function (i) { return !cat || i.category === cat || (!i.category && cat === 'Goods'); });
  if (S.item && !items.some(function (i) { return String(i.id) === S.item; })) S.item = '';
  var m = main();
  m.innerHTML = banner(title, 'layers') + cards([{c: 'c', i: 'box', l: 'Balance (qty)', id: 'il_c1'}, {c: 'y', i: 'scale', l: 'Balance (kg)', id: 'il_c2'}, {c: 'g', i: 'down', l: 'In / Out in period', id: 'il_c3'}, {c: 'p', i: 'list', l: 'Entries', id: 'il_c4'}]) +
    '<div class="cf-filter"><label class="w2">Select Item<select id="il_f1"><option value="">Choose item</option>' + items.map(function (i) { return '<option value="' + i.id + '">' + esc(i.label || itemKey(i)) + '</option>'; }).join('') + '</select></label>' +
    '<label>From Date<input type="date" id="il_f2" value="' + S.from + '"></label><label>To Date<input type="date" id="il_f3" value="' + S.to + '"></label><button class="cf-btn y" id="il_go" type="button">' + ic('filter') + ' Generate</button></div>' +
    panel('Item ledger', 'list', 'il_t');
  $('il_f1').value = S.item; $('il_go').onclick = run; $('il_f1').onchange = run; onEnter(['il_f2', 'il_f3'], run);
  $('il_t').innerHTML = empty('Choose an item', 'Pick the item and press Generate.'); setv('il_t_n', '0 entries');
  wireX(m, function () { var L = S.L; if (!L) return null; return {name: 'item_ledger_' + S.from + '_' + S.to + '.csv', rows: [['Date', 'Document', 'Godown', 'In', 'Out', 'Balance', 'Note'], ['', 'Opening', '', '', '', L.opening, '']].concat(L.rows.map(function (r) { return [dmY(r.date), r.doc, r.godown, r.in || '', r.out || '', r.balance, r.note]; }))}; });
  async function run() {
    S.item = $('il_f1').value; S.from = $('il_f2').value || mstart(); S.to = $('il_f3').value || today();
    if (!S.item) { toast('Choose the item first.', 'e'); return; }
    try { S.L = await busy(get('/api/stock/ledger?item_id=' + S.item + '&from=' + S.from + '&to=' + S.to)); draw(); }
    catch (e) { if (!e.stale) $('il_t').innerHTML = errHtml(e); }
  }
  function draw() {
    var L = S.L, it = (W.ITEMS || []).filter(function (i) { return String(i.id) === S.item; })[0] || {}, w = +it.weight_kg || 0;
    var tin = sum(L.rows, function (r) { return r.in; }), tout = sum(L.rows, function (r) { return r.out; });
    setv('il_c1', num(L.closing) + ' <small style="font-size:12px;color:#94a3b8">' + esc(it.unit || '') + '</small>'); setv('il_c2', w ? num(L.closing * w) + ' kg' : '&ndash;');
    setv('il_c3', num(tin) + ' / ' + num(tout)); setv('il_c4', L.rows.length); setv('il_t_n', L.rows.length + ' entries');
    $('il_t').innerHTML = '<table class="cf-t"><thead><tr><th>Date</th><th>Document</th><th>Godown</th><th class="n">In</th><th class="n">Out</th><th class="n">Balance</th>' + (w ? '<th class="n">Balance (kg)</th>' : '') + '<th class="l">Note</th></tr></thead><tbody>' +
      '<tr class="cf-open"><td>' + dmy(S.from) + '</td><td>Opening</td><td>&ndash;</td><td class="n">&ndash;</td><td class="n">&ndash;</td><td class="n">' + num(L.opening) + '</td>' + (w ? '<td class="n">' + num(L.opening * w) + '</td>' : '') + '<td></td></tr>' +
      L.rows.map(function (r) { return '<tr><td>' + dmy(r.date) + '</td><td><span class="cf-vno" style="cursor:default">' + esc(r.doc) + '</span></td><td>' + esc(r.godown || '-') + '</td><td class="n cf-g">' + dash(r.in) + '</td><td class="n cf-r">' + dash(r.out) + '</td><td class="n"><b>' + num(r.balance) + '</b></td>' + (w ? '<td class="n">' + num(r.balance * w) + '</td>' : '') + '<td class="l">' + esc(r.note || '') + '</td></tr>'; }).join('') +
      '</tbody><tfoot><tr><td colspan="3" class="n">CLOSING</td><td class="n">' + num(tin) + '</td><td class="n">' + num(tout) + '</td><td class="n">' + num(L.closing) + '</td>' + (w ? '<td class="n">' + num(L.closing * w) + '</td>' : '') + '<td></td></tr></tfoot></table>';
  }
  if (S.item) await run();
}

/* ================= register the screens ================= */
reg('cashbook', scrCash);
reg('daybook', function (a) { return a === 'JV' ? scrJV() : CF.orig.daybook.apply(this, arguments); });
reg('voucher', function (a) { return a === 'journal' ? scrJV(true) : CF.orig.voucher.apply(this, arguments); });
reg('ledger', function (a) { return a === 'head' ? scrHead() : scrParty(a === 'party' || a === '' || a == null ? null : a); });
reg('aging', function (a) { return scrAging(a || 'customer'); });
reg('tb', function () { return scrFin('tb'); });
reg('pl', function () { return scrFin('pl'); });
reg('bs', function () { return scrFin('bs'); });
reg('invlist', function (a) { return a === 'SI' || a === 'PI' ? scrRegister(a) : CF.orig.invlist.apply(this, arguments); });
reg('sledger', function (a) { return scrItemLedger(a); });
W.SCREENS.cf_purchases = function () { return CF.on ? scrInvoices('PI') : (W.SCREENS.invlist || W.SCREENS.dash)('PI'); };
W.SCREENS.cf_sales = function () { return CF.on ? scrInvoices('SI') : (W.SCREENS.invlist || W.SCREENS.dash)('SI'); };

/* menu: list screens like Classic */
(function () {
  var MN = W.MENU; if (!Array.isArray(MN)) return;
  function grp(k) { return MN.filter(function (g) { return g.k === k; })[0]; }
  function addAfter(g, label, item) {
    if (!g || !g.items || g.items.some(function (x) { return x[1] === item[1] && String(x[2]) === String(item[2]); })) return;
    var i = -1; g.items.forEach(function (x, n) { if (x[0] === label) i = n; });
    if (i < 0) g.items.unshift(item); else g.items.splice(i + 1, 0, item);
  }
  addAfter(grp('pur'), 'Purchase invoice', ['Purchase list', 'cf_purchases', '', 'view']);
  addAfter(grp('sal'), 'Sale invoice', ['Sale invoices list', 'cf_sales', '', 'view']);
  var rep = grp('rep');
  if (rep) rep.items.forEach(function (x) { if (x[1] === 'invlist' && x[2] === 'PI') x[0] = 'Purchase ledger'; if (x[1] === 'invlist' && x[2] === 'SI' && x[0] === 'Sales') x[0] = 'Sale ledger'; });
  var jv = grp('jv'); if (jv) jv.items.forEach(function (x) { if (x[1] === 'daybook' && x[2] === 'JV') x[0] = 'Journal vouchers (list)'; });
})();

/* start */
if (CF.on) D.body.classList.add('cfm');
if ($('app')) {
  try { decorate(); } catch (e) { console.error('[cfm]', e); }
  if (CF.on && typeof W.shell === 'function' && W.ME) {
    var cur = W.CUR || ['dash', ''];
    try { W.shell(); W.go(cur[0], cur[1] || undefined); } catch (e) { console.error('[cfm] restart', e); }
  }
} else if (!CF.on) { var t = setInterval(function () { if ($('app')) { clearInterval(t); classicBtn(); } }, 500); }
})();
