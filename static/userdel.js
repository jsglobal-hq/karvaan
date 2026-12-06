/* Karvaan v12x - delete a user (only the admin), and the list of deleted users.
   v12y - several roles for one user: tick the roles (each role stays on its own).
   Copyright (c) 2026 Manesh Kumar. Licensed under FSL-1.1-ALv2 (see LICENSE.md). */
(function () {
  'use strict';
  var W = window, D = document;
  if (typeof W.SCREENS !== 'object' || typeof W.api !== 'function') return;
  function $(i) { return D.getElementById(i); }
  function esc(s) { return String(s == null ? '' : s).replace(/[&<>"']/g, function (c) { return {'&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;'}[c]; }); }
  function admin() { return !!(W.ME && W.ME.role === 'admin'); }
  function say(t, ok) {
    var m = $('udm');
    if (!m) { m = D.createElement('div'); m.id = 'udm'; var c = $('main').querySelector('.card'); ($('main')).insertBefore(m, c || null); }
    m.innerHTML = '<div class="msg ' + (ok ? 'k' : 'e') + '">' + esc(t) + '</div>';
    m.scrollIntoView({block: 'nearest'});
  }

  var _users = W.SCREENS.users, FLASH = '';
  if (!_users || _users._v12x) return;
  W.SCREENS.users = async function () {
    var r = await _users.apply(this, arguments);
    try { if (typeof W.can === 'function' && W.can('users')) await rolesUI(); } catch (e) {}
    if (!admin()) return r;
    try { add(); if (FLASH) { say(FLASH, true); FLASH = ''; } await deleted(); } catch (e) {}
    return r;
  };
  W.SCREENS.users._v12x = true;

  /* ---------- several roles: tick boxes ---------- */
  var ROLES = [];
  function parts(r) { return String(r || '').split('+').filter(Boolean); }
  function lab(r) { var t = ROLES.filter(function (x) { return x.role === r; })[0], s = t ? t.text : r, k = s.indexOf(':'); return k > 0 ? s.slice(0, k) : s; }
  function chips(r) { return parts(r).map(function (x) { return '<span class="rl-chip">' + esc(lab(x)) + '</span>'; }).join(''); }
  function boxes(id, sel) {
    return '<div class="rl-box" id="' + id + '">' + ROLES.filter(function (x) { return x.role.indexOf('+') < 0; }).map(function (x) {
      return '<label class="rl-ck" title="' + esc(x.text) + '"><input type="checkbox" value="' + esc(x.role) + '"' + (sel.indexOf(x.role) >= 0 ? ' checked' : '') + '>' + esc(lab(x.role)) + '</label>';
    }).join('') + '</div>';
  }
  function ticked(id) { return [].map.call(D.querySelectorAll('#' + id + ' input:checked'), function (x) { return x.value; }); }
  async function rolesUI() {
    if (!$('rlcss')) {
      var st = D.createElement('style'); st.id = 'rlcss';
      st.textContent = '.rl-box{display:flex;flex-wrap:wrap;gap:6px 14px;margin:6px 0}#main label.rl-ck{display:flex;flex-direction:row;align-items:center;gap:5px;font-size:13px;color:inherit}' +
        '.rl-chip{display:inline-block;padding:1px 8px;border-radius:9px;background:#eef2ff;color:#3730a3;font-size:12px;margin:1px 4px 1px 0}.rl-ed{margin-top:6px;padding:8px;border:1px solid #e2e8f0;border-radius:8px}';
      D.head.appendChild(st);
    }
    ROLES = await W.api('GET', '/api/roles', 0, 0, 0, 1);
    var us = await W.api('GET', '/api/users', 0, 0, 0, 1), role = {};
    us.forEach(function (u) { role[u.username] = u.role; });
    var ur = $('ur');
    if (ur && !$('urs')) {                                      // Add user: tick the roles
      var l = ur.closest('label') || ur; l.style.display = 'none';
      l.insertAdjacentHTML('afterend', '<div style="flex-basis:100%"><b>Roles</b> <span class="muted">(tick one or more; the user can do the work of each ticked role)</span>' + boxes('urs', []) + '</div>');
      if ($('ub')) $('ub').onclick = function () {
        var rs = ticked('urs'); if (!rs.length) return W.msg ? W.msg($('um'), 'Tick at least one role') : W.alert('Tick at least one role');
        W.api('POST', '/api/users', {username: $('uu').value, full_name: $('uf').value, password: $('up').value, role: rs.join('+')})
          .then(function () { W.go('users'); }).catch(function (e) { if (W.msg) W.msg($('um'), e.message); else W.alert(e.message); });
      };
    }
    [].forEach.call(D.querySelectorAll('#main select[onchange^="setRole("]'), function (sel) {
      var m = /setRole\('([^']+)'/.exec(sel.getAttribute('onchange') || ''); if (!m) return;
      var name = m[1], td = sel.parentNode, cur = role[name] || '';
      td.innerHTML = '<div>' + chips(cur) + ' <a class="l" data-rl="' + esc(name) + '">Change roles</a></div>';
    });
    var tb = D.querySelector('#main [data-rl]'); tb = tb ? tb.closest('table') : null;      // your own row: the roles as text
    if (tb && W.ME) {
      var hs = [].map.call(tb.querySelectorAll('tr:first-child th'), function (h) { return h.textContent.trim().toLowerCase(); }), k = hs.indexOf('role');
      [].forEach.call(tb.querySelectorAll('tr'), function (tr) {
        var c = tr.children;
        if (k < 0 || !c[k] || !c[0] || c[0].textContent.trim() !== W.ME.username || c[k].children.length) return;
        c[k].innerHTML = chips(role[W.ME.username] || W.ME.role);
      });
    }
    [].forEach.call(D.querySelectorAll('#main [data-rl]'), function (a) {
      a.onclick = function () {
        var name = a.getAttribute('data-rl'), box = a.closest('td'), id = 'rle_' + name.replace(/[^a-z0-9]/gi, '_');
        if ($(id)) return;
        box.insertAdjacentHTML('beforeend', '<div class="rl-ed" id="' + id + '">' + boxes(id + 'b', parts(role[name])) +
          '<div class="row"><button type="button" data-s="1">Save roles</button><button type="button" class="sec2" data-c="1">Cancel</button></div><div class="rl-m"></div></div>');
        var ed = $(id);
        ed.querySelector('[data-c]').onclick = function () { ed.remove(); };
        ed.querySelector('[data-s]').onclick = async function () {
          var rs = ticked(id + 'b'), mm = ed.querySelector('.rl-m');
          if (!rs.length) { mm.innerHTML = '<div class="msg e">Tick at least one role</div>'; return; }
          if (!W.confirm('Give ' + name + ' these roles: ' + rs.map(lab).join(' + ') + '? ' + name + ' will be logged out.')) return;
          try { await W.api('POST', '/api/users/' + encodeURIComponent(name) + '/roles', {roles: rs}); W.go('users'); }
          catch (e) { mm.innerHTML = '<div class="msg e">' + esc(e.message) + '</div>'; }
        };
      };
    });
  }

  function add() {
    var me = (W.ME || {}).username;
    [].forEach.call(D.querySelectorAll('#main a[onclick^="rpw("]'), function (a) {
      var m = /rpw\('([^']+)'\)/.exec(a.getAttribute('onclick') || ''); if (!m) return;
      var name = m[1]; if (name === me || a.parentNode.querySelector('[data-del]')) return;
      a.parentNode.insertAdjacentHTML('beforeend', ' &middot; <a class="l" style="color:#b91c1c" data-del="' + esc(name) + '">Delete</a>');
    });
    [].forEach.call(D.querySelectorAll('#main [data-del]'), function (a) {
      a.onclick = function () { del(a.getAttribute('data-del')); };
    });
  }

  async function del(name) {
    if (!W.confirm('Delete the user ' + name + '?\n\n' + name + ' is signed out at once and cannot log in again. Everything ' + name +
      ' entered stays in the books and in the activity log. This cannot be undone (you can make a new user later).')) return;
    var t = W.prompt('To delete, type the user name: ' + name);
    if (t == null) return;
    if (String(t).trim().toLowerCase() !== name.toLowerCase()) return say('The name did not match. ' + name + ' is not deleted.');
    var why = W.prompt('Reason (written in the activity log):', '') || '';
    try {
      await W.api('POST', '/api/users/' + encodeURIComponent(name) + '/delete', {reason: why});
      FLASH = name + ' is deleted.';
      W.go('users');
    } catch (e) { say(e.message); }
  }

  async function deleted() {
    var L = await W.api('GET', '/api/users-deleted', 0, 0, 0, 1);
    if (!L.length || $('udel')) return;
    var box = D.createElement('div'); box.className = 'card'; box.id = 'udel';
    box.innerHTML = '<h3>Deleted users</h3><table><tr><th>User</th><th>Role</th><th>Name</th><th>Deleted</th><th>By</th><th>Reason</th></tr>' +
      L.map(function (u) {
        return '<tr><td>' + esc(u.username) + '</td><td>' + esc(u.role) + '</td><td>' + esc(u.full_name) + '</td><td>' + esc(String(u.deleted_at || '').replace('T', ' ')) +
          '</td><td>' + esc(u.deleted_by) + '</td><td>' + esc(u.reason) + '</td></tr>';
      }).join('') + '</table>';
    $('main').appendChild(box);
  }
})();
