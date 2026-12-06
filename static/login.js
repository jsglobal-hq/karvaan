/* v12 Karvaan login page.
   Log in, forgot password (the owner gives a 6-digit reset code), change my password,
   log out of all devices, and the owner's reset requests list.
   Loaded after the ERP's own script (static/app.html); it replaces renderLogin, chpw and rpw. */
(function () {
  'use strict';
  var W = window, D = document;
  if (W.__seLogin) return;
  W.__seLogin = 1;
  var SE = { flash: null, minutes: 30, waiting: 0 };
  W.SE_LOGIN = SE;

  function $(i) { return D.getElementById(i); }
  function esc(s) { return String(s == null ? '' : s).replace(/[&<>"']/g, function (c) { return { '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c]; }); }
  function store(k, v) {
    try {
      if (v === undefined) return W.localStorage.getItem(k);
      if (v === null) W.localStorage.removeItem(k); else W.localStorage.setItem(k, v);
    } catch (e) { return null; }
    return null;
  }
  function me() { return W.ME || null; }
  function allowed(p) { try { return typeof W.can === 'function' && !!W.can(p); } catch (e) { return false; } }

  async function req(method, url, body) {
    var o = { method: method, headers: {}, credentials: 'same-origin' };
    if (body) { o.body = JSON.stringify(body); o.headers['Content-Type'] = 'application/json'; }
    var r = await fetch(url, o), j = {};
    try { j = await r.json(); } catch (e) { /* not json */ }
    if (!r.ok) { var er = new Error(j.error || ('Error ' + r.status)); er.status = r.status; throw er; }
    return j;
  }

  /* ------------------------------------------------------------ icons */
  var IC = {
    user: '<circle cx="12" cy="8" r="4"/><path d="M4 21a8 8 0 0 1 16 0"/>',
    lock: '<rect x="4" y="10" width="16" height="11" rx="2.5"/><path d="M8 10V7a4 4 0 0 1 8 0v3"/>',
    eye: '<path d="M2 12s3.6-7 10-7 10 7 10 7-3.6 7-10 7S2 12 2 12z"/><circle cx="12" cy="12" r="3"/>',
    eyeoff: '<path d="M3 3l18 18"/><path d="M10.6 5.1A10.7 10.7 0 0 1 12 5c6.4 0 10 7 10 7a17.6 17.6 0 0 1-3.2 4.2M6.6 6.6C3.9 8.4 2 12 2 12s3.6 7 10 7a10.4 10.4 0 0 0 5.4-1.6"/><path d="M9.9 9.9a3 3 0 0 0 4.2 4.2"/>',
    back: '<path d="M15 18l-6-6 6-6"/>',
    check: '<path d="M5 12.5l4.5 4.5L19 7.5"/>',
    key: '<circle cx="7.5" cy="15.5" r="4.5"/><path d="M10.7 12.3L20 3M16 7l3 3M14 9l2 2"/>',
    hash: '<path d="M5 9h14M5 15h14M10 4L8 20M16 4l-2 16"/>',
    info: '<circle cx="12" cy="12" r="9"/><path d="M12 11v5M12 8h.01"/>',
    alert: '<path d="M12 3.5l9 16H3z"/><path d="M12 10v4M12 17h.01"/>',
    devices: '<rect x="2" y="4" width="14" height="10" rx="1.5"/><path d="M6 18h6M9 14v4"/><rect x="17.5" y="8" width="4.5" height="12" rx="1"/>',
    copy: '<rect x="9" y="9" width="11" height="11" rx="2"/><path d="M5 15V5a2 2 0 0 1 2-2h8"/>',
    x: '<path d="M6 6l12 12M18 6L6 18"/>',
    out: '<path d="M15 4h4v16h-4M10 8l-4 4 4 4M6 12h11"/>'
  };
  function ic(n, s) {
    s = s || 18;
    return '<svg viewBox="0 0 24 24" width="' + s + '" height="' + s + '" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true">' + IC[n] + '</svg>';
  }

  /* ------------------------------------------------------------ the godown stack (brand panel picture) */
  function sack(x, y, fill, print) {
    var p = 'M' + (x + 8) + ' ' + (y + 10) + 'C' + (x + 50) + ' ' + (y - 2) + ' ' + (x + 100) + ' ' + (y - 2) + ' ' + (x + 142) + ' ' + (y + 10) +
      'C' + (x + 154) + ' ' + (y + 30) + ' ' + (x + 154) + ' ' + (y + 48) + ' ' + (x + 142) + ' ' + (y + 68) +
      'C' + (x + 100) + ' ' + (y + 80) + ' ' + (x + 50) + ' ' + (y + 80) + ' ' + (x + 8) + ' ' + (y + 68) +
      'C' + (x - 4) + ' ' + (y + 48) + ' ' + (x - 4) + ' ' + (y + 30) + ' ' + (x + 8) + ' ' + (y + 10) + 'Z';
    var ears = 'M' + (x + 8) + ' ' + (y + 10) + 'l-7-6M' + (x + 142) + ' ' + (y + 10) + 'l7-6M' + (x + 142) + ' ' + (y + 68) + 'l7 6M' + (x + 8) + ' ' + (y + 68) + 'l-7 6';
    var seam = 'M' + (x + 21) + ' ' + (y + 13) + 'C' + (x + 14) + ' ' + (y + 30) + ' ' + (x + 14) + ' ' + (y + 48) + ' ' + (x + 21) + ' ' + (y + 65);
    var s = '<path d="' + p + '" fill="' + fill + '"/><path d="' + p + '"/><path d="' + ears + '"/><path d="' + seam + '" stroke-dasharray="2 5" opacity=".7"/>';
    if (print) {
      s += '<text x="' + (x + 80) + '" y="' + (y + 43) + '" text-anchor="middle" font-size="25" font-weight="800" letter-spacing="4" fill="#c7d6fb" stroke="none" opacity=".85">KV</text>' +
        '<text x="' + (x + 80) + '" y="' + (y + 60) + '" text-anchor="middle" font-size="10.5" font-weight="700" letter-spacing="3" fill="#c7d6fb" stroke="none" opacity=".6">50 KG</text>';
    }
    return s;
  }
  function stack() {
    var rows = [[270, [20, 170, 320, 470], '#19316f'], [200, [95, 245, 395], '#1b3576'], [130, [170, 320], '#1d397e'], [60, [245], '#203e86']];
    var out = '';
    rows.forEach(function (r, ri) {
      r[1].forEach(function (x, xi) { out += sack(x, r[0], r[2], ri === 1 && xi === 1); });
    });
    var pallet = '<path d="M4 350H620M4 360H620" opacity=".55"/><path d="M40 350v10M300 350v10M580 350v10" stroke-width="7" opacity=".35"/>';
    return '<svg viewBox="0 0 640 372" role="img" aria-label="Bags stacked in the godown" fill="none" stroke="#a9bff2" stroke-width="1.6" stroke-linejoin="round" stroke-linecap="round" font-family="Plus Jakarta Sans,Segoe UI,Arial,sans-serif">' +
      '<g stroke-opacity=".62">' + out + '</g>' + pallet + '</svg>';
  }

  /* ------------------------------------------------------------ styles */
  function both(sel, body) { return '#se-login ' + sel + ',#se-modal ' + sel + '{' + body + '}'; }
  function css() {
    if (!$('se-font') && !D.querySelector('link[href*="Plus+Jakarta"]')) {
      var l = D.createElement('link'); l.id = 'se-font'; l.rel = 'stylesheet';
      l.href = 'https://fonts.googleapis.com/css2?family=Plus+Jakarta+Sans:wght@400;500;600;700;800&display=swap';
      D.head.appendChild(l);
    }
    if ($('se-css')) return;
    var c =
      '#se-login,#se-modal,#se-pill{--navy:#1e3a8a;--navy2:#132760;--blue:#1d4ed8;--ink:#1b2430;--mut:#5b6678;--line:#d3dbe8;--bg:#f4f7fb;--soft:#eef4ff;' +
      'font-family:"Plus Jakarta Sans","Segoe UI",system-ui,-apple-system,Roboto,Arial,sans-serif;color:var(--ink);-webkit-font-smoothing:antialiased;text-align:left}' +
      '#se-login *,#se-modal *{box-sizing:border-box}' +
      '#se-login{position:fixed;inset:0;z-index:2000;display:grid;grid-template-columns:minmax(380px,44%) 1fr;background:#fff;overflow:auto}' +
      '#se-login .se-brand{position:relative;overflow:hidden;min-height:100vh;display:flex;flex-direction:column;padding:34px 44px 40px;color:#fff;' +
      'background:radial-gradient(120% 70% at 0% 0%,#28499f 0%,#1e3a8a 46%,#132760 100%)}' +
      '#se-login .se-mark{display:flex;align-items:center;gap:12px;position:relative;z-index:1}' +
      '#se-login .se-logo,#se-modal .se-logo{display:inline-grid;place-items:center;flex:none;width:40px;height:40px;border-radius:10px;background:linear-gradient(135deg,#fff,#dbe7ff);' +
      'color:#1e3a8a;font-weight:800;font-size:13px;letter-spacing:.02em;box-shadow:inset 0 0 0 1px rgba(255,255,255,.4),0 4px 14px rgba(8,20,60,.35)}' +
      '#se-login .se-word{font-weight:700;font-size:17px;letter-spacing:.16em;white-space:nowrap}' +
      '#se-login .se-stack{position:absolute;left:-26px;right:-90px;bottom:150px;pointer-events:none}' +
      '#se-login .se-stack svg{display:block;width:100%;height:auto}' +
      '#se-login .se-about{margin-top:auto;position:relative;z-index:1}' +
      '#se-login .se-tag{font-size:23px;line-height:1.28;font-weight:700;margin:0 0 8px;max-width:17ch;color:#fff}' +
      '#se-login .se-date{font-size:14px;color:#b6c7f1;margin:0}' +
      '#se-login .se-pane{display:flex;flex-direction:column;min-height:100vh;padding:40px 8vw 28px}' +
      '#se-login .se-form{width:100%;max-width:380px;margin:auto 0}' +
      '#se-login .se-foot{font-size:13px;color:var(--mut);margin:28px 0 0}' +
      '#se-login .se-view{animation:se-fade .18s ease-out}' +
      '@keyframes se-fade{from{opacity:0}to{opacity:1}}' +
      both('.se-h', 'font-size:30px;line-height:1.15;font-weight:800;letter-spacing:-.01em;margin:0 0 8px;color:var(--ink)') +
      '#se-modal .se-h{font-size:21px}' +
      both('.se-sub', 'font-size:15px;line-height:1.55;color:var(--mut);margin:0 0 26px;max-width:44ch') +
      '#se-modal .se-sub{font-size:14px;margin-bottom:18px}' +
      both('.se-field', 'margin:16px 0 0') +
      both('form>.se-field:first-child,.se-field.first', 'margin-top:0') +
      both('.se-l', 'display:block;font-size:13.5px;font-weight:600;color:var(--ink);margin:0 0 6px;flex-direction:row') +
      both('.se-lrow', 'display:flex;justify-content:space-between;align-items:baseline;gap:12px') +
      both('.se-in', 'position:relative;display:flex;align-items:center') +
      both('.se-in>svg', 'position:absolute;left:14px;color:#8a96a8;pointer-events:none;transition:color .15s') +
      both('.se-in:focus-within>svg', 'color:var(--blue)') +
      both('.se-in input', 'display:block;width:100%;height:48px;margin:0;border:1px solid var(--line);border-radius:10px;background:#fff;padding:0 46px 0 42px;' +
        'font:inherit;font-size:15px;color:var(--ink);outline:none;box-shadow:none;min-width:0;transition:border-color .15s,box-shadow .15s') +
      both('.se-in input:focus', 'border-color:var(--blue);box-shadow:0 0 0 3px rgba(29,78,216,.16)') +
      both('.se-in input.bad', 'border-color:#dc2626') +
      both('.se-in input.se-code', 'font-size:22px;font-weight:700;letter-spacing:.42em;font-variant-numeric:tabular-nums') +
      both('.se-in input.se-code::placeholder', 'color:#c3cbd8;letter-spacing:.42em') +
      both('.se-eye', 'position:absolute;right:6px;width:36px;height:36px;min-width:0;margin:0;padding:0;display:grid;place-items:center;border:0;border-radius:8px;' +
        'background:transparent;color:#8a96a8;cursor:pointer;box-shadow:none') +
      both('.se-eye:hover', 'color:var(--ink);background:var(--bg)') +
      both('.se-a', 'color:var(--blue);font-weight:600;font-size:13.5px;text-decoration:none;cursor:pointer') +
      both('.se-a:hover', 'text-decoration:underline') +
      both('.se-caps', 'display:flex;gap:6px;align-items:center;font-size:13px;font-weight:600;color:#a15c07;margin:8px 0 0') +
      both('.se-caps[hidden]', 'display:none') +
      both('.se-meter', 'display:flex;gap:4px;align-items:center;margin:8px 0 0;color:#cbd3df') +
      both('.se-meter i', 'flex:1;height:4px;border-radius:2px;background:#e3e8f0') +
      both('.se-meter i.on', 'background:currentColor') +
      both('.se-meter span', 'min-width:70px;text-align:right;font-size:12.5px;font-weight:600') +
      both('.se-btn', 'display:inline-flex;align-items:center;justify-content:center;gap:8px;width:100%;height:48px;margin:22px 0 0;padding:0 18px;border:0;border-radius:10px;' +
        'background:var(--navy);color:#fff;font:inherit;font-size:15px;font-weight:700;cursor:pointer;box-shadow:0 1px 0 rgba(8,20,60,.2);transition:background .15s;min-width:0;text-transform:none;letter-spacing:0;white-space:nowrap') +
      both('.se-btn svg', 'flex:none') +
      both('.se-btn:hover', 'background:var(--blue);color:#fff') +
      both('.se-btn:disabled', 'opacity:.78;cursor:progress') +
      both('.se-btn.ghost', 'background:#fff;color:var(--ink);border:1px solid var(--line);box-shadow:none') +
      both('.se-btn.ghost:hover', 'background:var(--bg);color:var(--ink)') +
      both('.se-btn.danger', 'background:#fff;color:#b91c1c;border:1px solid #f3c4c4;box-shadow:none') +
      both('.se-btn.danger:hover', 'background:#fef2f2;color:#b91c1c') +
      both('.se-btn.danger.armed', 'background:#b91c1c;color:#fff;border-color:#b91c1c') +
      both('a:focus-visible,button:focus-visible', 'outline:3px solid rgba(29,78,216,.45);outline-offset:2px') +
      both('.se-spin', 'width:16px;height:16px;border:2px solid rgba(255,255,255,.45);border-top-color:#fff;border-radius:50%;animation:se-rot .7s linear infinite') +
      '@keyframes se-rot{to{transform:rotate(360deg)}}' +
      both('.se-msg', 'display:flex;gap:10px;align-items:flex-start;padding:11px 13px;margin:16px 0 0;border:1px solid;border-radius:10px;font-size:14px;line-height:1.45') +
      both('.se-msg svg', 'flex:none;margin-top:1px') +
      both('.se-msg.e', 'background:#fef2f2;border-color:#fecaca;color:#b91c1c') +
      both('.se-msg.ok', 'background:#ecfdf5;border-color:#a7f3d0;color:#047857') +
      both('.se-msg.info', 'background:var(--soft);border-color:#c9d8f7;color:#1e3a8a') +
      '#se-login .se-flash{margin:0 0 22px}' +
      both('.se-back', 'display:inline-flex;align-items:center;gap:4px;margin:0 0 24px;color:var(--mut);font-size:14px;font-weight:600;text-decoration:none;cursor:pointer') +
      both('.se-back:hover', 'color:var(--ink)') +
      both('.se-alt', 'font-size:14px;color:var(--mut);margin:18px 0 0') +
      both('.se-badge', 'width:56px;height:56px;border-radius:16px;display:grid;place-items:center;margin:0 0 20px') +
      both('.se-badge.ok', 'background:#ecfdf5;color:#059669') +
      both('.se-badge.key', 'background:var(--soft);color:var(--navy)') +
      '@media (max-width:860px){#se-login{grid-template-columns:1fr;grid-template-rows:auto 1fr}' +
      '#se-login .se-brand{min-height:0;padding:16px 20px;flex-direction:row;align-items:center}' +
      '#se-login .se-stack,#se-login .se-about{display:none}#se-login .se-word{font-size:14px}#se-login .se-logo{width:36px;height:36px;font-size:12px}' +
      '#se-login .se-pane{min-height:0;padding:30px 20px 24px}#se-login .se-form{margin:0}#se-login .se-h{font-size:26px}}' +
      '@media (max-height:700px) and (min-width:861px){#se-login .se-stack{bottom:150px;left:-6px;right:-20px}}' +
      '@media (max-height:580px) and (min-width:861px){#se-login .se-stack{display:none}}' +
      '@media (prefers-reduced-motion:reduce){#se-login .se-view{animation:none}#se-login .se-spin,#se-modal .se-spin{animation-duration:2.4s}}' +
      /* modal */
      '#se-modal{position:fixed;inset:0;z-index:3000;display:flex;align-items:flex-start;justify-content:center;padding:8vh 16px 16px;overflow:auto;background:rgba(14,24,52,.48)}' +
      '#se-modal .se-mbox{position:relative;width:100%;max-width:460px;padding:26px 26px 22px;border-radius:14px;background:#fff;box-shadow:0 24px 60px rgba(8,20,60,.3)}' +
      '#se-modal.wide .se-mbox{max-width:660px}' +
      '#se-modal .se-x{position:absolute;top:12px;right:12px;width:34px;height:34px;min-width:0;padding:0;margin:0;display:grid;place-items:center;border:0;border-radius:8px;background:transparent;color:var(--mut);cursor:pointer;box-shadow:none}' +
      '#se-modal .se-x:hover{background:var(--bg);color:var(--ink)}' +
      '#se-modal .se-mact{display:flex;justify-content:flex-end;gap:10px;margin:22px 0 0}' +
      '#se-modal .se-mact .se-btn,#se-modal .se-rq .se-btn,#se-modal .se-mrow .se-btn,#se-modal .se-give .se-btn{width:auto;height:42px;margin:0}' +
      '#se-modal .se-sep{height:1px;margin:22px 0 18px;background:#e6ebf2}' +
      '#se-modal .se-mrow{display:flex;align-items:center;justify-content:space-between;gap:16px}' +
      '#se-modal .se-mrow b{display:block;font-size:14.5px}' +
      '#se-modal .se-mrow .se-btn{flex:none}' +
      '#se-modal .se-mrow p{margin:3px 0 0;font-size:13px;line-height:1.45;color:var(--mut)}' +
      '#se-modal .se-codebox{display:flex;align-items:center;justify-content:space-between;gap:12px;margin:0 0 6px;padding:14px 16px;border:1px dashed #98b1ec;border-radius:12px;background:var(--soft)}' +
      '#se-modal .se-codebox b{font-size:32px;font-weight:800;letter-spacing:.16em;font-variant-numeric:tabular-nums;color:var(--navy)}' +
      '#se-modal .se-codebox .se-btn{width:auto;height:38px;margin:0}' +
      '#se-modal .se-note{font-size:13.5px;line-height:1.5;color:var(--mut);margin:8px 0 0}' +
      '#se-modal .se-issued{margin:0 0 18px}' +
      '#se-modal .se-rq{display:flex;align-items:center;gap:12px;padding:12px 0;border-top:1px solid #e8edf4}' +
      '#se-modal .se-rq:first-child{border-top:0}' +
      '#se-modal .se-who{flex:1;min-width:0}' +
      '#se-modal .se-who b{display:block;font-size:14.5px;overflow:hidden;text-overflow:ellipsis;white-space:nowrap}' +
      '#se-modal .se-who span{display:block;font-size:12.5px;color:var(--mut);margin-top:2px}' +
      '#se-modal .se-rq .se-btn{height:36px;padding:0 14px;font-size:13.5px}' +
      '#se-modal .se-pl{display:inline-flex;align-items:center;padding:3px 9px;border-radius:999px;font-size:12px;font-weight:700;white-space:nowrap}' +
      '#se-modal .se-pl.wait{background:#fff4dd;color:#9a5a05}#se-modal .se-pl.issued{background:var(--soft);color:var(--navy)}' +
      '#se-modal .se-pl.used{background:#ecfdf5;color:#047857}#se-modal .se-pl.expired,#se-modal .se-pl.cancelled{background:#f1f4f8;color:#5b6678}' +
      '#se-modal .se-empty{padding:18px 0 4px;color:var(--mut);font-size:14px;line-height:1.5}' +
      '#se-modal .se-give{display:flex;align-items:flex-end;gap:10px;margin:0;flex-wrap:wrap}' +
      '#se-modal .se-give select{height:42px;min-width:200px;flex:1;border:1px solid var(--line);border-radius:10px;padding:0 12px;font:inherit;font-size:14px;background:#fff;color:var(--ink)}' +
      '#se-modal h3{font-size:14.5px;font-weight:700;margin:0 0 10px;color:var(--ink)}' +
      '@media (max-width:560px){#se-modal{padding:12px}#se-modal .se-mbox{padding:22px 18px 18px}#se-modal .se-mrow{flex-direction:column;align-items:stretch}#se-modal .se-rq{flex-wrap:wrap}}' +
      /* floating notice for the owner / manager */
      '#se-pill{position:fixed;right:18px;bottom:46px;z-index:1500;display:flex;align-items:center;gap:9px;padding:9px 16px 9px 10px;border:0;border-radius:999px;' +
      'background:#1e3a8a;color:#fff;font:600 13.5px "Plus Jakarta Sans","Segoe UI",system-ui,Arial,sans-serif;box-shadow:0 10px 26px rgba(8,20,60,.3);cursor:pointer}' +
      '#se-pill:hover{background:#1d4ed8}#se-pill b{display:grid;place-items:center;min-width:24px;height:24px;padding:0 6px;border-radius:999px;background:#fff;color:#1e3a8a;font-size:12.5px}' +
      '#se-pill:focus-visible{outline:3px solid rgba(29,78,216,.45);outline-offset:2px}' +
      '.se-ucard .se-cnt{display:inline-grid;place-items:center;min-width:20px;height:20px;padding:0 5px;margin-left:6px;border-radius:999px;background:#1e3a8a;color:#fff;font-size:12px}';
    var st = D.createElement('style'); st.id = 'se-css'; st.textContent = c; D.head.appendChild(st);
  }

  /* ------------------------------------------------------------ shared bits */
  function field(label, id, o) {
    o = o || {};
    var pw = o.type === 'password';
    var lab = '<label class="se-l" for="' + id + '">' + esc(label) + '</label>';
    return '<div class="se-field' + (o.first ? ' first' : '') + '">' + (o.right ? '<div class="se-lrow">' + lab + o.right + '</div>' : lab) +
      '<div class="se-in">' + ic(o.icon || (pw ? 'lock' : 'user')) +
      '<input id="' + id + '" type="' + (o.type || 'text') + '"' + (o.ac ? ' autocomplete="' + o.ac + '"' : '') + (o.attrs || '') +
      ' value="' + esc(o.value || '') + '">' +
      (pw ? '<button type="button" class="se-eye" data-for="' + id + '" aria-label="Show password" tabindex="-1">' + ic('eye') + '</button>' : '') +
      '</div>' + (pw ? '<div class="se-caps" hidden>' + ic('alert', 15) + 'Caps Lock is on</div>' : '') +
      (o.meter ? '<div class="se-meter" data-for="' + id + '"><i></i><i></i><i></i><i></i><span></span></div>' : '') + '</div>';
  }
  function say(el, text, kind) {
    if (typeof el === 'string') el = $(el);
    if (!el) return;
    if (!text) { el.innerHTML = ''; return; }
    var k = kind || 'e';
    el.innerHTML = '<div class="se-msg ' + k + '">' + ic(k === 'ok' ? 'check' : k === 'info' ? 'info' : 'alert', 18) + '<span>' + esc(text) + '</span></div>';
  }
  function busy(btn, on, text) {
    if (!btn) return;
    if (on) { btn._t = btn.innerHTML; btn.disabled = true; btn.innerHTML = '<span class="se-spin" aria-hidden="true"></span>' + esc(text || 'Please wait'); }
    else { btn.disabled = false; if (btn._t != null) btn.innerHTML = btn._t; }
  }
  function strength(p) {
    if (!p) return [0, ''];
    if (p.length < 6) return [1, 'Too short'];
    var s = 1;
    if (p.length >= 10) s++;
    if (/[a-z]/.test(p) && /[A-Z]/.test(p)) s++;
    if (/\d/.test(p)) s++;
    if (/[^A-Za-z0-9]/.test(p)) s++;
    s = Math.min(4, s);
    return [s, ['', 'Weak', 'Fair', 'Good', 'Strong'][s]];
  }
  var METER = ['#cbd3df', '#dc2626', '#d97706', '#2563eb', '#059669'];
  function wire(root) {
    root.querySelectorAll('.se-eye').forEach(function (b) {
      b.onclick = function () {
        var i = $(b.dataset.for); if (!i) return;
        var show = i.type === 'password';
        i.type = show ? 'text' : 'password';
        b.innerHTML = ic(show ? 'eyeoff' : 'eye');
        b.setAttribute('aria-label', show ? 'Hide password' : 'Show password');
        i.focus();
      };
    });
    root.querySelectorAll('input[type=password]').forEach(function (i) {
      var caps = i.closest('.se-field') && i.closest('.se-field').querySelector('.se-caps');
      var chk = function (e) { if (caps && e.getModifierState) caps.hidden = !e.getModifierState('CapsLock'); };
      i.addEventListener('keydown', chk); i.addEventListener('keyup', chk);
      i.addEventListener('blur', function () { if (caps) caps.hidden = true; });
    });
    root.querySelectorAll('.se-meter').forEach(function (m) {
      var i = $(m.dataset.for); if (!i) return;
      var up = function () {
        var r = strength(i.value);
        m.style.color = METER[r[0]];
        m.querySelectorAll('i').forEach(function (b, k) { b.classList.toggle('on', k < r[0]); });
        m.querySelector('span').textContent = r[1];
      };
      i.addEventListener('input', up); up();
    });
    root.querySelectorAll('input').forEach(function (i) { i.addEventListener('input', function () { i.classList.remove('bad'); }); });
    root.querySelectorAll('form').forEach(function (f) {
      f.addEventListener('keydown', function (e) {           // Enter goes to the next empty box, the last one submits
        if (e.key !== 'Enter' || e.target.tagName !== 'INPUT') return;
        var ins = Array.prototype.slice.call(f.querySelectorAll('input')).filter(function (x) { return !x.disabled && x.offsetParent !== null; });
        var k = ins.indexOf(e.target);
        if (k >= 0 && k < ins.length - 1 && !ins[k + 1].value) { e.preventDefault(); ins[k + 1].focus(); }
      });
    });
  }
  function bad(id, text, msgEl) { var i = $(id); if (i) { i.classList.add('bad'); i.focus(); } say(msgEl, text); return false; }
  function greet() { var h = new Date().getHours(); return h < 5 ? 'Welcome back' : h < 12 ? 'Good morning' : h < 17 ? 'Good afternoon' : 'Good evening'; }
  function today() {
    try { return new Date().toLocaleDateString('en-GB', { weekday: 'long', day: 'numeric', month: 'long', year: 'numeric' }); }
    catch (e) { return new Date().toDateString(); }
  }
  function plural(n, w) { return n + ' ' + w + (n === 1 ? '' : 's'); }

  /* ------------------------------------------------------------ login page */
  var V = {};      // views
  var LAST = { user: '' };

  function renderLogin(opts) {
    css();
    opts = opts || {};
    closeModal(); pill(0);
    var root = $('root'); if (!root) return;
    var flash = opts.flash || SE.flash; SE.flash = null;
    LAST.user = opts.user || store('se_last_user') || '';
    D.title = 'Log in - Karvaan';
    root.innerHTML = '<div id="se-login">' +
      '<aside class="se-brand"><div class="se-mark"><span class="se-logo">K</span><span class="se-word">KARVAAN</span></div>' +
      '<div class="se-stack">' + stack() + '</div>' +
      '<div class="se-about"><p class="se-tag">Stores, gas stations, distribution and wholesale</p><p class="se-date">' + esc(today()) + '</p></div></aside>' +
      '<main class="se-pane"><div class="se-form" id="se-view"></div><p class="se-foot">Trouble logging in? Ask the owner or manager.</p></main></div>';
    show('login', { flash: flash });
  }

  function show(name, data) {
    var box = $('se-view'); if (!box) return;
    box.innerHTML = '<div class="se-view">' + V[name].html(data || {}) + '</div>';
    wire(box);
    if (V[name].init) V[name].init(data || {});
  }
  function back(e) { if (e) e.preventDefault(); show('login'); }
  D.addEventListener('keydown', function (e) {
    if (e.key === 'Escape' && $('se-login') && !$('se-modal') && !$('se-p')) { e.preventDefault(); show('login'); }
  });

  V.login = {
    html: function (d) {
      return '<h1 class="se-h">' + greet() + '</h1><p class="se-sub">Log in to the Karvaan.</p>' +
        (d.flash ? '<div class="se-flash">' + '<div class="se-msg ok">' + ic('check') + '<span>' + esc(d.flash) + '</span></div></div>' : '') +
        '<form id="se-f" novalidate>' +
        field('Username', 'se-u', { ac: 'username', value: LAST.user, attrs: ' autocapitalize="none" spellcheck="false"' }) +
        field('Password', 'se-p', { type: 'password', ac: 'current-password', right: '<a class="se-a" id="se-fg" href="#">Forgot password?</a>' }) +
        '<div id="se-m" role="alert"></div><button class="se-btn" id="se-go" type="submit">Log in</button></form>';
    },
    init: function () {
      (LAST.user ? $('se-p') : $('se-u')).focus();
      $('se-fg').onclick = function (e) { e.preventDefault(); LAST.user = $('se-u').value.trim(); show('forgot'); };
      $('se-f').onsubmit = async function (e) {
        e.preventDefault();
        var u = $('se-u').value.trim(), p = $('se-p').value, m = $('se-m'), b = $('se-go');
        if (!u) return bad('se-u', 'Enter your username.', m);
        if (!p) return bad('se-p', 'Enter your password.', m);
        say(m, ''); busy(b, true, 'Logging in');
        try {
          await req('POST', '/api/login', { username: u, password: p });
          store('se_last_user', u.toLowerCase());
          await W.boot();
        } catch (er) {
          busy(b, false); say(m, er.message);
          var pi = $('se-p'); if (pi) { pi.classList.add('bad'); pi.select(); }
        }
      };
    }
  };

  V.forgot = {
    html: function () {
      return '<a class="se-back" id="se-bk" href="#">' + ic('back') + 'Back to log in</a>' +
        '<h1 class="se-h">Reset your password</h1>' +
        '<p class="se-sub">Enter your username. The owner gets your request and gives you a 6-digit code.</p>' +
        '<form id="se-f" novalidate>' + field('Username', 'se-u', { ac: 'username', value: LAST.user, attrs: ' autocapitalize="none" spellcheck="false"' }) +
        '<div id="se-m" role="alert"></div><button class="se-btn" id="se-go" type="submit">Send request</button></form>' +
        '<p class="se-alt">Already have a code? <a class="se-a" id="se-hc" href="#">Enter code</a></p>';
    },
    init: function () {
      $('se-u').focus();
      $('se-bk').onclick = back;
      $('se-hc').onclick = function (e) { e.preventDefault(); LAST.user = $('se-u').value.trim(); show('reset'); };
      $('se-f').onsubmit = async function (e) {
        e.preventDefault();
        var u = $('se-u').value.trim(), m = $('se-m'), b = $('se-go');
        if (!u) return bad('se-u', 'Enter your username.', m);
        busy(b, true, 'Sending');
        try {
          var r = await req('POST', '/api/password/forgot', { username: u });
          LAST.user = u; SE.minutes = r.minutes || 30; show('sent');
        } catch (er) { busy(b, false); say(m, er.message); }
      };
    }
  };

  V.sent = {
    html: function () {
      return '<div class="se-badge key">' + ic('key', 26) + '</div><h1 class="se-h">Request sent</h1>' +
        '<p class="se-sub">Ask the owner or manager for your 6-digit code. The code works for ' + SE.minutes + ' minutes and only once.</p>' +
        '<button class="se-btn" id="se-go" type="button" style="margin-top:0">Enter code</button>' +
        '<p class="se-alt"><a class="se-a" id="se-bk" href="#">Back to log in</a></p>';
    },
    init: function () { $('se-go').focus(); $('se-go').onclick = function () { show('reset'); }; $('se-bk').onclick = back; }
  };

  V.reset = {
    html: function () {
      return '<a class="se-back" id="se-bk" href="#">' + ic('back') + 'Back to log in</a>' +
        '<h1 class="se-h">Set a new password</h1><p class="se-sub">Use the 6-digit code you got from the owner.</p>' +
        '<form id="se-f" novalidate>' +
        field('Username', 'se-u', { ac: 'username', value: LAST.user, attrs: ' autocapitalize="none" spellcheck="false"' }) +
        field('Reset code', 'se-c', { icon: 'hash', ac: 'one-time-code', attrs: ' class="se-code" inputmode="numeric" placeholder="000000"' }) +
        field('New password', 'se-n', { type: 'password', ac: 'new-password', meter: 1 }) +
        field('Confirm new password', 'se-n2', { type: 'password', ac: 'new-password' }) +
        '<div class="se-msg info">' + ic('devices') + '<span>Resetting the password logs this account out on every computer, laptop and phone.</span></div>' +
        '<div id="se-m" role="alert"></div><button class="se-btn" id="se-go" type="submit">Reset password</button></form>';
    },
    init: function () {
      (LAST.user ? $('se-c') : $('se-u')).focus();
      $('se-bk').onclick = back;
      $('se-c').addEventListener('input', function () { var v = this.value.replace(/\D/g, '').slice(0, 6); if (v !== this.value) this.value = v; });
      $('se-f').onsubmit = async function (e) {
        e.preventDefault();
        var u = $('se-u').value.trim(), c = $('se-c').value.replace(/\D/g, ''), n = $('se-n').value, n2 = $('se-n2').value, m = $('se-m'), b = $('se-go');
        if (!u) return bad('se-u', 'Enter your username.', m);
        if (c.length !== 6) return bad('se-c', 'Enter the 6-digit reset code.', m);
        if (n.length < 6) return bad('se-n', 'New password must be at least 6 characters.', m);
        if (n !== n2) return bad('se-n2', 'The two new passwords do not match.', m);
        busy(b, true, 'Resetting');
        try {
          var r = await req('POST', '/api/password/reset', { username: u, code: c, password: n, confirm: n2 });
          LAST.user = r.username || u; store('se_last_user', LAST.user);
          show('done', { devices: r.devices || 0 });
        } catch (er) {
          busy(b, false); say(m, er.message);
          if (/code/i.test(er.message)) { var ci = $('se-c'); ci.classList.add('bad'); ci.select(); }
        }
      };
    }
  };

  V.done = {
    html: function (d) {
      return '<div class="se-badge ok">' + ic('check', 28) + '</div><h1 class="se-h">Password reset</h1>' +
        '<p class="se-sub">' + (d.devices ? 'Logged out on ' + plural(d.devices, 'device') + '. ' : 'All devices are logged out. ') +
        'Log in with your new password.</p><button class="se-btn" id="se-go" type="button" style="margin-top:0">Log in</button>';
    },
    init: function () { $('se-go').focus(); $('se-go').onclick = function () { show('login'); }; }
  };

  function loggedOut(text) {
    var u = (me() && me().username) || store('se_last_user') || '';
    try { W.ME = null; } catch (e) { /* ignore */ }
    renderLogin({ flash: text, user: u });
  }

  /* ------------------------------------------------------------ modal */
  function closeModal() { var m = $('se-modal'); if (m) m.remove(); }
  function modal(html, wide) {
    css(); closeModal();
    var m = D.createElement('div'); m.id = 'se-modal'; if (wide) m.className = 'wide';
    m.innerHTML = '<div class="se-mbox" role="dialog" aria-modal="true"><button class="se-x" type="button" aria-label="Close">' + ic('x') + '</button><div class="se-mbody">' + html + '</div></div>';
    D.body.appendChild(m);
    m.addEventListener('mousedown', function (e) { if (e.target === m) closeModal(); });
    m.querySelector('.se-x').onclick = closeModal;
    hookClose(m); wire(m);
    var f = m.querySelector('.se-mbody input'); if (f) setTimeout(function () { f.focus(); }, 30);
    return m;
  }
  function hookClose(m) { m.querySelectorAll('[data-close]').forEach(function (b) { b.onclick = closeModal; }); }
  function setBody(html) { var m = $('se-modal'); if (!m) return null; m.querySelector('.se-mbody').innerHTML = html; hookClose(m); wire(m); return m; }
  D.addEventListener('keydown', function (e) { if (e.key === 'Escape' && $('se-modal')) { e.preventDefault(); e.stopPropagation(); closeModal(); } }, true);
  function armed(btn, label, fn) {       // a risky button needs a second press
    btn.onclick = function () {
      if (!btn.classList.contains('armed')) {
        var t = btn.innerHTML; btn.classList.add('armed'); btn.textContent = label;
        setTimeout(function () { if (btn.isConnected && btn.classList.contains('armed')) { btn.classList.remove('armed'); btn.innerHTML = t; } }, 4000);
        return;
      }
      btn.classList.remove('armed'); fn();
    };
  }
  function copyText(t, btn) {
    var done = function () { if (btn) { var o = btn.innerHTML; btn.innerHTML = ic('check', 16) + 'Copied'; setTimeout(function () { if (btn.isConnected) btn.innerHTML = o; }, 1600); } };
    try { navigator.clipboard.writeText(t).then(done, function () { }); } catch (e) { /* no clipboard */ }
  }
  function genPassword() {
    var a = 'abcdefghjkmnpqrstuvwxyzABCDEFGHJKLMNPQRSTUVWXYZ23456789', out = '';
    var r = new Uint32Array(10);
    try { W.crypto.getRandomValues(r); } catch (e) { for (var k = 0; k < 10; k++) r[k] = Math.floor(Math.random() * 1e9); }
    for (var i = 0; i < 10; i++) out += a[r[i] % a.length];
    return out;
  }

  /* ------------------------------------------------------------ change my password (user menu) */
  function chpw() {
    modal('<h2 class="se-h">Change my password</h2>' +
      '<p class="se-sub">After the change you are logged out on every device, including this one.</p>' +
      '<form id="se-cf" novalidate>' +
      field('Current password', 'se-cp', { type: 'password', ac: 'current-password', first: 1 }) +
      field('New password', 'se-cn', { type: 'password', ac: 'new-password', meter: 1 }) +
      field('Confirm new password', 'se-cn2', { type: 'password', ac: 'new-password' }) +
      '<div id="se-cm" role="alert"></div>' +
      '<div class="se-mact"><button class="se-btn ghost" type="button" data-close>Cancel</button><button class="se-btn" id="se-cg" type="submit">Change password</button></div></form>' +
      '<div class="se-sep"></div><div class="se-mrow"><div><b>Log out all my devices</b><p>For a shared or lost phone or laptop. Your password stays the same.</p></div>' +
      '<button class="se-btn danger" id="se-lo" type="button">' + ic('out', 16) + 'Log out everywhere</button></div>');
    $('se-cf').onsubmit = async function (e) {
      e.preventDefault();
      var c = $('se-cp').value, n = $('se-cn').value, n2 = $('se-cn2').value, m = $('se-cm'), b = $('se-cg');
      if (!c) return bad('se-cp', 'Enter your current password.', m);
      if (n.length < 6) return bad('se-cn', 'New password must be at least 6 characters.', m);
      if (n !== n2) return bad('se-cn2', 'The two new passwords do not match.', m);
      if (n === c) return bad('se-cn', 'New password must be different from the current password.', m);
      busy(b, true, 'Changing');
      try {
        var r = await req('POST', '/api/password/change', { current: c, password: n, confirm: n2 });
        closeModal();
        loggedOut('Password changed. ' + (r.devices > 1 ? 'Logged out on ' + plural(r.devices, 'device') + '. ' : 'You are logged out. ') + 'Log in with your new password.');
      } catch (er) { busy(b, false); say(m, er.message); }
    };
    armed($('se-lo'), 'Press again to log out everywhere', async function () {
      var b = $('se-lo'); busy(b, true, 'Logging out');
      try {
        var r = await req('POST', '/api/logout-all');
        closeModal(); loggedOut('Logged out on ' + plural(r.devices || 1, 'device') + '. Log in again to continue.');
      } catch (er) { busy(b, false); say('se-cm', er.message); }
    });
  }

  /* ------------------------------------------------------------ owner: reset someone's password (Users screen) */
  function rpw(u) {
    modal('<h2 class="se-h">Reset password for ' + esc(u) + '</h2>' +
      '<p class="se-sub">' + esc(u) + ' is logged out on every device when the password changes.</p>' +
      '<form id="se-rf" novalidate>' +
      field('New password', 'se-rn', { icon: 'lock', ac: 'off', meter: 1, first: 1, right: '<a class="se-a" id="se-rgen" href="#">Make one for me</a>' }) +
      '<div id="se-rm" role="alert"></div>' +
      '<div class="se-mact"><button class="se-btn ghost" type="button" id="se-rcode">Give a reset code instead</button><button class="se-btn" id="se-rs" type="submit">Save new password</button></div></form>');
    $('se-rgen').onclick = function (e) { e.preventDefault(); var i = $('se-rn'); i.value = genPassword(); i.dispatchEvent(new Event('input')); i.focus(); };
    $('se-rcode').onclick = function () { issue(u, null); };
    $('se-rf').onsubmit = async function (e) {
      e.preventDefault();
      var n = $('se-rn').value, m = $('se-rm'), b = $('se-rs');
      if (n.length < 6) return bad('se-rn', 'Password must be at least 6 characters.', m);
      busy(b, true, 'Saving');
      try {
        await req('POST', '/api/users/' + encodeURIComponent(u) + '/password', { password: n });
        if (me() && me().username === u) { closeModal(); loggedOut('Password changed. You are logged out on all devices. Log in with your new password.'); return; }
        setBody('<div class="se-badge ok">' + ic('check', 28) + '</div><h2 class="se-h">Password saved for ' + esc(u) + '</h2>' +
          '<p class="se-sub">' + esc(u) + ' is now logged out on all devices. Give this password to ' + esc(u) + '.</p>' +
          '<div class="se-codebox"><b style="letter-spacing:.06em;font-size:24px">' + esc(n) + '</b><button class="se-btn ghost" id="se-cpy" type="button">' + ic('copy', 16) + 'Copy</button></div>' +
          '<div class="se-mact"><button class="se-btn" type="button" data-close>Done</button></div>');
        $('se-cpy').onclick = function () { copyText(n, this); };
      } catch (er) { busy(b, false); say(m, er.message); }
    };
  }

  /* ------------------------------------------------------------ owner / manager: reset requests */
  var PL = { requested: ['wait', 'Waiting for code'], issued: ['issued', 'Code given'], used: ['used', 'Password reset'], expired: ['expired', 'Code expired'], cancelled: ['cancelled', 'Cancelled'] };
  function hm(ts) { return ts ? String(ts).slice(11, 16) : ''; }
  function dayOf(ts) { return ts ? String(ts).slice(0, 10) : ''; }
  async function desk(issuedHtml) {
    modal('<h2 class="se-h">Password reset requests</h2>' +
      '<p class="se-sub">Give a 6-digit code to the person who asked. They enter it on the login page and set a new password. A code works for ' + SE.minutes + ' minutes and only once.</p>' +
      '<div id="se-di" class="se-issued">' + (issuedHtml || '') + '</div><div id="se-dl"><p class="se-empty">Loading requests...</p></div><div id="se-dg"></div>', true);
    await deskList();
  }
  async function deskList() {
    var box = $('se-dl'); if (!box) return;
    var r;
    try { r = await req('GET', '/api/password/requests'); } catch (er) { say(box, er.message); return; }
    SE.minutes = r.minutes || SE.minutes; pill(r.waiting || 0);
    var nd = (W.pkNow ? W.pkNow() : new Date()), t = nd.getFullYear() + '-' + ('0' + (nd.getMonth() + 1)).slice(-2) + '-' + ('0' + nd.getDate()).slice(-2);
    box.innerHTML = r.rows.length ? r.rows.map(function (x) {
      var p = PL[x.status] || ['expired', x.status], when;
      if (x.status === 'issued') when = 'Code given by ' + esc(x.issued_by) + ', works until ' + hm(x.expires);
      else if (x.status === 'used') when = 'New password set at ' + hm(x.used_at) + (dayOf(x.used_at) !== t ? ' on ' + dayOf(x.used_at) : '');
      else when = 'Asked at ' + hm(x.requested_at) + (dayOf(x.requested_at) !== t ? ' on ' + dayOf(x.requested_at) : '');
      var act = x.status === 'used' ? '' :
        x.status === 'issued' ? '<button class="se-btn ghost" data-cancel="' + esc(x.username) + '" type="button">Cancel code</button><button class="se-btn" data-give="' + esc(x.username) + '" type="button">New code</button>' :
          '<button class="se-btn" data-give="' + esc(x.username) + '" type="button">Give code</button>';
      return '<div class="se-rq"><div class="se-who"><b>' + esc(x.full_name || x.username) + '</b><span>' + esc(x.username) + (x.role && x.role !== x.username ? ', ' + esc(x.role) : '') + '. ' + when + '</span></div>' +
        '<span class="se-pl ' + p[0] + '">' + p[1] + '</span>' + act + '</div>';
    }).join('') : '<p class="se-empty">No reset requests. When someone presses Forgot password on the login page, the request shows here.</p>';
    box.querySelectorAll('[data-give]').forEach(function (b) { b.onclick = function () { issue(b.dataset.give, b); }; });
    box.querySelectorAll('[data-cancel]').forEach(function (b) {
      b.onclick = async function () { busy(b, true, 'Cancelling'); try { await req('POST', '/api/password/cancel', { username: b.dataset.cancel }); deskList(); } catch (er) { busy(b, false); alert(er.message); } };
    });
    if (allowed('users') && $('se-dg') && !$('se-gu')) {
      try {
        var us = await req('GET', '/api/users');
        var mine = me() ? me().username : '';
        var opts = us.filter(function (u) { return u.active && u.username !== mine; }).map(function (u) { return '<option value="' + esc(u.username) + '">' + esc(u.username + (u.full_name ? ' (' + u.full_name + ')' : '')) + '</option>'; }).join('');
        if (opts) {
          $('se-dg').innerHTML = '<div class="se-sep"></div><h3>Give a code to someone who did not ask</h3><div class="se-give"><select id="se-gu" aria-label="User">' + opts + '</select>' +
            '<button class="se-btn ghost" id="se-gb" type="button">Give code</button></div>';
          $('se-gb').onclick = function () { issue($('se-gu').value, $('se-gb')); };
        }
      } catch (er) { /* list of users is optional */ }
    }
  }
  async function issue(u, btn) {
    if (btn) busy(btn, true, 'Making code');
    try {
      var r = await req('POST', '/api/password/issue', { username: u });
      var code = String(r.code), pretty = code.slice(0, 3) + ' ' + code.slice(3);
      var until = new Date(Date.now() + (r.minutes || 30) * 60000);
      var html = '<div class="se-codebox"><b>' + pretty + '</b><button class="se-btn ghost" id="se-cpy" type="button">' + ic('copy', 16) + 'Copy</button></div>' +
        '<p class="se-note">Tell this code to <b>' + esc(r.username) + '</b>. It works until ' + ('0' + until.getHours()).slice(-2) + ':' + ('0' + until.getMinutes()).slice(-2) +
        ' and only once. The code is shown only now.</p>';
      if ($('se-di')) { $('se-di').innerHTML = html; deskList(); }
      else { await desk(html); }
      var cb = $('se-cpy'); if (cb) cb.onclick = function () { copyText(code, cb); };
    } catch (er) {
      if (btn) busy(btn, false);
      var target = $('se-rm') || $('se-di'); if (target) say(target, er.message); else alert(er.message);
    }
  }

  /* ------------------------------------------------------------ floating notice for waiting requests */
  function pill(n) {
    SE.waiting = n;
    var p = $('se-pill');
    if (!n || $('se-login') || !me()) { if (p) p.remove(); return; }
    css();
    if (!p) {
      p = D.createElement('button'); p.id = 'se-pill'; p.type = 'button';
      p.onclick = function () { desk(); };
      D.body.appendChild(p);
    }
    p.innerHTML = '<b>' + n + '</b>' + (n === 1 ? 'Password reset request' : 'Password reset requests');
  }
  async function checkRequests() {
    if (!me() || !allowed('approve') || $('se-login')) { pill(0); return; }
    try { var r = await req('GET', '/api/password/requests?count=1'); pill(r.waiting || 0); }
    catch (er) { pill(0); }
  }

  /* ------------------------------------------------------------ Users screen: passwords and devices */
  function hookUsers() {
    var S = W.SCREENS;
    if (!S || !S.users || S.users._se) return;
    var orig = S.users;
    S.users = async function () {
      var res = await orig.apply(this, arguments);
      try { await usersCard(); } catch (e) { /* the screen still works */ }
      return res;
    };
    S.users._se = 1;
  }
  async function usersCard() {
    var main = $('main'); if (!main || !allowed('users')) return;
    var us = await req('GET', '/api/users'), cnt = await req('GET', '/api/password/requests?count=1');
    var mine = me() ? me().username : '';
    var opts = us.filter(function (u) { return u.active; }).map(function (u) { return '<option value="' + esc(u.username) + '">' + esc(u.username + (u.full_name ? ' (' + u.full_name + ')' : '')) + '</option>'; }).join('');
    var card = D.createElement('div'); card.className = 'card se-ucard';
    card.innerHTML = '<h3>Passwords and devices</h3><div class="row"><button id="se-ud" type="button">Reset requests' + (cnt.waiting ? '<span class="se-cnt">' + cnt.waiting + '</span>' : '') + '</button>' +
      '<label>User<select id="se-us">' + opts + '</select></label><button class="sec2" id="se-uc" type="button">Give reset code</button>' +
      '<button class="sec2" id="se-ul" type="button">Log out on all devices</button></div>' +
      '<p class="muted">A new password always logs that user out on every computer, laptop and phone.</p><div id="se-um"></div>';
    var h2 = main.querySelector('h2');
    if (h2 && h2.nextSibling) main.insertBefore(card, h2.nextSibling); else main.appendChild(card);
    $('se-ud').onclick = function () { desk(); };
    $('se-uc').onclick = function () {
      var u = $('se-us').value;
      if (u === mine) { chpw(); return; }
      issue(u, null);
    };
    $('se-ul').onclick = async function () {
      var u = $('se-us').value, b = this;
      if (!confirm('Log out ' + u + ' on all devices now?')) return;
      busy(b, true, 'Logging out');
      try {
        var r = await req('POST', '/api/users/' + encodeURIComponent(u) + '/logout-all');
        if (u === mine) { loggedOut('Logged out on ' + plural(r.devices || 1, 'device') + '. Log in again to continue.'); return; }
        busy(b, false);
        var el = $('se-um'); if (el) el.innerHTML = '<div class="msg k">' + esc(u) + ' is logged out on ' + plural(r.devices || 0, 'device') + '.</div>';
      } catch (er) { busy(b, false); var el2 = $('se-um'); if (el2) el2.innerHTML = '<div class="msg e">' + esc(er.message) + '</div>'; }
    };
  }

  /* ------------------------------------------------------------ install */
  W.renderLogin = renderLogin;
  W.chpw = chpw;
  W.rpw = rpw;
  W.seResetDesk = desk;
  hookUsers();
  var _boot = W.boot;
  if (typeof _boot === 'function' && !_boot._se) {
    W.boot = async function () {
      var r = await _boot.apply(this, arguments);
      hookUsers();
      setTimeout(checkRequests, 1200);
      return r;
    };
    W.boot._se = 1;
  }
  setInterval(checkRequests, 90000);
  setTimeout(checkRequests, 3000);
  if ($('lu') && $('lb')) renderLogin();          // the old login was already on screen
})();
