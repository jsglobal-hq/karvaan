/* Karvaan languages: shows the screens in the user's language.
   Copyright (c) 2026 Manesh Kumar. Licensed under FSL-1.1-ALv2 (see LICENSE.md).

   English is the base language: every screen is written in English. This file swaps the English
   words on the page for the words in /ui/i18n/<code>.json just before the page is drawn,
   so no screen code has to change. Urdu and Arabic also turn the page right-to-left.

   Pick a language from the list at the top of the screen (or open any page with ?lang=ur).
   To find words that still have no translation: in the browser console run
       KV_I18N.collect(true)        then click around the screens
       KV_I18N.missing()            copies the untranslated words as JSON
   Add them to static/i18n/<code>.json and run  python3 tools/i18n_check.py  */
(function () {
  'use strict';
  var LANGS = [
    ['en', 'English'], ['ur', 'اردو', 1], ['ar', 'العربية', 1],
    ['hi', 'हिन्दी'], ['bn', 'বাংলা'], ['tr', 'Türkçe'],
    ['id', 'Bahasa Indonesia'], ['es', 'Español'], ['fr', 'Français'], ['sw', 'Kiswahili']
  ];
  var W = window, D = document, ROOT = D.documentElement;
  function store(k, v) { try { if (v === undefined) return localStorage.getItem(k); localStorage.setItem(k, v); } catch (e) {} return null; }
  function find(c) { for (var i = 0; i < LANGS.length; i++) if (LANGS[i][0] === c) return LANGS[i]; return null; }

  /* region from the server (Settings > Region): currency, date format, time zone, default language */
  var LOC = {currency: 'Rs', date_format: 'DD-MM-YYYY', tz_min: null, lang: 'en'};
  try { var lx = new XMLHttpRequest(); lx.open('GET', '/api/locale', false); lx.send(); if (lx.status === 200) LOC = JSON.parse(lx.responseText) || LOC; } catch (e) {}
  W.KV_LOCALE = LOC;
  var CUR = LOC.currency && LOC.currency !== 'Rs' ? LOC.currency : null;
  var DF = LOC.date_format && LOC.date_format !== 'DD-MM-YYYY' ? LOC.date_format : null;

  var q = (location.search.match(/[?&]lang=([a-z]{2,3})\b/) || [])[1];
  if (q && find(q)) store('kv_lang', q);
  var info = find(store('kv_lang')) || find(LOC.lang) || LANGS[0], LANG = info[0];
  var collecting = store('kv_i18n_collect') === '1';
  var DICT = null, LOWER = null, MISSING = {};

  ROOT.lang = LANG;
  ROOT.classList.add('lang-' + LANG);
  if (info[2]) ROOT.dir = 'rtl';

  var SKIP = { SCRIPT: 1, STYLE: 1, TEXTAREA: 1, CODE: 1, PRE: 1, NOSCRIPT: 1, SVG: 1, svg: 1 };
  var ATTRS = ['placeholder', 'title', 'aria-label'];
  var LETTER = /[A-Za-z]/;
  var TAIL = /^(.*?[A-Za-z)])(\s*(?::|\.\.\.|…|›|»|>|\*|\?)\s*)$/;

  var LEAD = /^((?:←|‹|«|\+|•|●)\s*)(.*)$/;
  var NUM = /\d[\d,.:\/-]*/g;
  function get(k) { return DICT[k] || LOWER[k.toLowerCase()] || null; }
  function look(k) {
    var t = get(k), m;
    if (t) return t;
    if ((m = k.match(LEAD))) { t = look(m[2]); if (t) return m[1] + t; }          // "← Back" "+ Item"
    if ((m = k.match(TAIL))) { t = get(m[1]); if (t) return t + m[2]; }           // "Date:" "More..." "Next ›"
    if (/\d/.test(k)) {                                                          // "You have 15 things to do" = "You have {0} things to do"
      var nums = [], tpl = k.replace(NUM, function (x) { nums.push(x); return '{' + (nums.length - 1) + '}'; });
      t = get(tpl);
      if (t) return t.replace(/\{(\d+)\}/g, function (a, i) { return nums[+i] != null ? nums[+i] : a; });
    }
    return null;
  }
  function tr(s) {
    if (!DICT) return null;
    var k = s.replace(/\s+/g, ' ').trim();
    if (!k || k.length > 600 || !LETTER.test(k)) return null;
    var t = look(k);
    if (!t && k.indexOf(' · ') > 0) {                                        // "Today · 06-12-2026": each part on its own
      var any = false, parts = k.split(' · ').map(function (p) { var x = LETTER.test(p) && look(p); if (x) any = true; return x || p; });
      if (any) t = parts.join(' · ');
    }
    if (!t && collecting && k.length < 600) { var n = 0, key = k.replace(NUM, function () { return '{' + (n++) + '}'; }); MISSING[key] = (MISSING[key] || 0) + 1; }
    return t || null;
  }

  /* Business words. The screens are written with the words of South Asian trade (godown, chalan, cheque, party, counter).
     With Settings > Region > Business words = International (the default), English screens use the words of
     US / UK retail and distribution instead: warehouse, delivery note, check, contact, register ... */
  var VOCAB = null;
  if (LANG === 'en' && (LOC.vocabulary || 'international') === 'international') {
    VOCAB = [];
    var W2 = function (from, to, plFrom, plTo) {          // every case: godown / Godown / GODOWN, and the plural
      var cap = function (x) { return x.charAt(0).toUpperCase() + x.slice(1); };
      [[plFrom || from + 's', plTo || to + 's'], [from, to]].forEach(function (p) {
        VOCAB.push([new RegExp('\\b' + p[0].toUpperCase().replace(/[.*+?^${}()|[\]\\\/]/g, '\\$&') + '\\b', 'g'), p[1].toUpperCase()]);
        VOCAB.push([new RegExp('\\b' + cap(p[0]).replace(/[.*+?^${}()|[\]\\\/]/g, '\\$&') + '\\b', 'g'), cap(p[1])]);
        VOCAB.push([new RegExp('\\b' + p[0].replace(/[.*+?^${}()|[\]\\\/]/g, '\\$&') + '\\b', 'g'), p[1]]);
      });
    };
    W2('delivery chalan', 'delivery note'); W2('chalan', 'delivery note'); W2('challan', 'delivery note');
    W2('godown', 'warehouse'); W2('gatepass', 'gate pass'); W2('post dated cheque', 'post-dated check');
    W2('cheque', 'check'); W2('party statement', 'contact statement'); W2('party', 'contact', 'parties', 'contacts');
    W2('head statement', 'ledger statement'); W2('journal voucher', 'journal entry', 'journal vouchers', 'journal entries');
    W2('voucher', 'entry', 'vouchers', 'entries'); W2('narration', 'memo'); W2('cash in hand', 'cash on hand');
    W2('sale aging', 'A/R aging'); W2('purchase aging', 'A/P aging'); W2('recovery', 'collections', 'recoveries', 'collections');
    W2('counter POS', 'POS register'); W2('POS counter', 'POS register'); W2('counter', 'register');
    W2('labour', 'labor'); W2('labourer', 'laborer');
    VOCAB.push([/\bM\.R\.P\./g, 'MSRP'], [/\bCash in Hand\b/g, 'Cash on Hand']);
    VOCAB.push([/\b(S|s)ale (invoices?|ledger|returns?|reports?|contracts?|bills?|register)\b/g, '$1ales $2'],
      [/\bSALE (INVOICES?|LEDGER|RETURNS?|REPORTS?|CONTRACTS?|BILLS?)\b/g, 'SALES $1'],
      [/\bSale price\b/g, 'Selling price'], [/\bsale price\b/g, 'selling price'], [/\bSALE PRICE\b/g, 'SELLING PRICE'],
      [/\bToday sale\b/g, "Today's sales"], [/\bSale this month\b/g, 'Sales this month']);
    VOCAB.push([/\bStock\b/g, 'Inventory'], [/\bSTOCK\b/g, 'INVENTORY'], [/\bstock in hand\b/g, 'inventory on hand']);
    VOCAB.push([/\bA\/r aging\b/g, 'A/R aging'], [/\bA\/p aging\b/g, 'A/P aging'], [/\bCredit days\b/g, 'Payment terms (days)']);
  }
  function words(s) {
    if (!VOCAB || !LETTER.test(s)) return s;
    for (var i = 0; i < VOCAB.length; i++) if (VOCAB[i][0].test(s)) { VOCAB[i][0].lastIndex = 0; s = s.replace(VOCAB[i][0], VOCAB[i][1]); }
    return s;
  }

  /* "Rs 1,200" -> "$1,200", "(Rs)" -> "($)"; "06-12-2026" -> the chosen date format */
  function region(s) {
    if (CUR && s.indexOf('Rs') >= 0)
      s = s.replace(/\bRs\.?(?![A-Za-z])( ?)(-?)(\d)?/g, function (m, sp, neg, d) {
        if (!d) return CUR + sp + neg;
        return neg + CUR + (/^[A-Za-z]/.test(CUR) ? ' ' : '') + d;                 // "Rs -970" -> "-$970"
      });
    if (DF && /\d{2}-\d{2}-\d{4}/.test(s))
      s = s.replace(/\b(\d{2})-(\d{2})-(\d{4})\b/g, function (m, d, mo, y) { return DF.replace('DD', d).replace('MM', mo).replace('YYYY', y); });
    if (DF === 'YYYY-MM-DD' && /\d{2}\/\d{2}\/\d{4}/.test(s))                // the day-first "06/12/2026" too (only to ISO: it cannot be read twice)
      s = s.replace(/\b(\d{2})\/(\d{2})\/(\d{4})\b/g, function (m, d, mo, y) { return y + '-' + mo + '-' + d; });
    return s;
  }

  function doText(n) {
    var cur = n.data;
    if (n.__kvT !== undefined && cur === n.__kvT) return;   // already ours
    var p = n.parentNode;
    if (!p) return;
    if (p.nodeName === 'OPTION' && !p.hasAttribute('value')) p.setAttribute('value', cur.trim());   // keep what the program reads
    var t;
    if (p.nodeName === 'TITLE') {                           // "Dashboard - My Company": only the first part
      var parts = cur.split(' - '); t = tr(parts[0]); if (t) { parts[0] = t; t = parts.join(' - '); }
    } else {
      t = tr(cur);
      if (t) t = cur.match(/^\s*/)[0] + t + cur.match(/\s*$/)[0];
    }
    t = region(words(t || cur));
    if (t !== cur) { n.__kvT = t; n.data = t; } else n.__kvT = cur;
  }

  function doAttrs(el) {
    if (!el.getAttribute) return;
    var a = el.__kvA || (el.__kvA = {});
    for (var i = 0; i < ATTRS.length; i++) {
      var v = el.getAttribute(ATTRS[i]);
      if (v && a[ATTRS[i]] !== v) { var t = words(tr(v) || v); a[ATTRS[i]] = t; if (t !== v) el.setAttribute(ATTRS[i], t); }
    }
    if (el.nodeName === 'INPUT' && /^(button|submit|reset)$/i.test(el.type || '')) {
      var bv = el.value; if (bv && a.value !== bv) { var bt = tr(bv); a.value = bt || bv; if (bt) el.value = bt; }
    }
  }

  function skipEl(el) {
    for (var e = el; e && e !== ROOT; e = e.parentNode) {
      if (SKIP[e.nodeName] || (e.hasAttribute && (e.hasAttribute('data-noi18n') || e.isContentEditable))) return true;
      if (e.classList && e.classList.contains('noi18n')) return true;
    }
    return false;
  }

  function walk(node) {
    if (!node || !node.isConnected) return;
    if (node.nodeType === 3) { if (!skipEl(node.parentNode)) doText(node); return; }
    if (node.nodeType !== 1 || skipEl(node)) return;
    doAttrs(node);
    var tw = D.createTreeWalker(node, 5 /* elements and text */, {
      acceptNode: function (n) {
        if (n.nodeType === 1) return (SKIP[n.nodeName] || n.hasAttribute('data-noi18n') || (n.classList && n.classList.contains('noi18n'))) ? 2 : 1;
        return 1;
      }
    });
    for (var n = tw.nextNode(); n; n = tw.nextNode()) { if (n.nodeType === 1) doAttrs(n); else doText(n); }
  }

  /* screens are drawn by many small scripts that sometimes read the English text right after drawing it,
     so the words are swapped once per frame, after those scripts have run and before the page is painted */
  var queue = [], planned = false;
  function plan(n, self) { queue.push(self ? [n] : n); if (!planned) { planned = true; (W.requestAnimationFrame || setTimeout)(flush); } }
  function flush() {
    planned = false; var q2 = queue; queue = []; if (!DICT && !CUR && !DF && !VOCAB) return;
    for (var i = 0; i < q2.length; i++) {
      var n = q2[i];
      if (Array.isArray(n)) { n = n[0]; if (n.isConnected && !skipEl(n)) { if (n.nodeType === 3) doText(n); else doAttrs(n); } }
      else walk(n);
    }
  }

  function start() {
    new MutationObserver(function (ms) {
      for (var i = 0; i < ms.length; i++) {
        var m = ms[i];
        if (m.type === 'childList') { for (var j = 0; j < m.addedNodes.length; j++) plan(m.addedNodes[j]); }
        else plan(m.target, true);                          // one changed text or attribute: only that one
      }
    }).observe(ROOT, { childList: true, subtree: true, characterData: true, attributes: true, attributeFilter: ATTRS });
    plan(ROOT);
  }

  function load(code, done) {
    var x = new XMLHttpRequest();
    x.open('GET', '/ui/i18n/' + code + '.json?v=1');
    x.onload = function () {
      var d = {};
      try { if (x.status === 200) d = JSON.parse(x.responseText) || {}; } catch (e) {}
      done(d);
    };
    x.onerror = function () { done({}); };
    x.send();
  }

  function use(d) {
    DICT = {}; LOWER = {};
    for (var k in d) if (d[k] && k.charAt(0) !== '_') { DICT[k] = d[k]; LOWER[k.toLowerCase()] = d[k]; }
    start();
  }

  /* the language list: in the top bar of the ERP, or in the corner of the log in page */
  function picker() {
    if (D.getElementById('kv-lang')) return true;
    var s = D.createElement('select');
    s.id = 'kv-lang'; s.className = 'noi18n'; s.title = 'Language'; s.setAttribute('aria-label', 'Language');
    LANGS.forEach(function (l) { var o = D.createElement('option'); o.value = l[0]; o.textContent = l[1]; if (l[0] === LANG) o.selected = true; s.appendChild(o); });
    s.onchange = function () { store('kv_lang', s.value); location.reload(); };
    var host = D.querySelector('#cf-top .cf-right');
    if (host) { s.className += ' kv-lang-bar'; host.insertBefore(s, host.firstChild); return true; }
    if (D.getElementById('login') || D.getElementById('lu')) { s.className += ' kv-lang-corner'; D.body.appendChild(s); return true; }
    return false;
  }
  var css = D.createElement('style');
  css.textContent =
    '#kv-lang{font:inherit;font-size:13px;border-radius:8px;padding:5px 6px;cursor:pointer;max-width:140px}' +
    'html[dir=rtl] #wk-bell{right:auto;left:14px}' +
    '#kv-lang.kv-lang-bar{background:rgba(255,255,255,.14);color:#fff;border:1px solid rgba(255,255,255,.35);margin-inline-end:6px}' +
    '#kv-lang.kv-lang-bar option{color:#1b2430}' +
    '#kv-lang.kv-lang-corner{position:fixed;top:12px;inset-inline-end:14px;z-index:9999;background:#fff;color:#1b2430;border:1px solid #c9d1db}' +
    'html[dir=rtl] body{font-family:"Noto Naskh Arabic","Segoe UI","Tahoma","Geeza Pro",system-ui,sans-serif}' +
    'html[dir=rtl] input,html[dir=rtl] select,html[dir=rtl] button{font-family:inherit}' +
    'html[dir=rtl] td,html[dir=rtl] th{text-align:start}' +
    'html[dir=rtl] td.r,html[dir=rtl] th.r,html[dir=rtl] .num{text-align:left;direction:ltr;unicode-bidi:plaintext}';
  (D.head || ROOT).appendChild(css);
  var tries = 0, tm = setInterval(function () { if (picker() || ++tries > 600) clearInterval(tm); }, 250);
  D.addEventListener('DOMContentLoaded', picker);

  W.KV_I18N = {
    lang: LANG, languages: LANGS.map(function (l) { return { code: l[0], name: l[1], rtl: !!l[2] }; }),
    set: function (c) { if (find(c)) { store('kv_lang', c); location.reload(); } },
    t: function (s) { return region(words((DICT && tr(s)) || s)); },
    money: function (s) { return region(String(s)); },
    collect: function (on) { store('kv_i18n_collect', on === false ? '0' : '1'); location.reload(); },
    missing: function () {
      var keys = Object.keys(MISSING).sort(function (a, b) { return MISSING[b] - MISSING[a]; }), o = {};
      keys.forEach(function (k) { o[k] = ''; });
      var j = JSON.stringify(o, null, 1);
      try { if (navigator.clipboard) navigator.clipboard.writeText(j); } catch (e) {}
      return j;
    }
  };

  if (LANG !== 'en') load(LANG, use);
  else if (collecting) use({});
  else if (CUR || DF || VOCAB) start();                // English, but another currency, date format or business words
})();
