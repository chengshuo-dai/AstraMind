/** Sign inAdmin page */

function formatApiDetail(data) {
  if (!data) return 'Request failed';
  var d = data.detail;
  if (typeof d === 'string') return d;
  if (Array.isArray(d)) {
    return d.map(function(x) {
      if (typeof x === 'string') return x;
      var loc = (x.loc && x.loc.length) ? x.loc.join('.') + ': ' : '';
      return loc + (x.msg || JSON.stringify(x));
    }).join('\n');
  }
  return String(d || data.message || 'Request failed');
}

function showLoginOverlay(msg) {
  var el = document.getElementById('loginOverlay');
  if (!el) return;
  el.classList.add('open');
  document.body.classList.add('login-lock');
  var err = document.getElementById('loginError');
  if (err) err.textContent = msg || '';
}

function hideLoginOverlay() {
  var el = document.getElementById('loginOverlay');
  if (el) el.classList.remove('open');
  document.body.classList.remove('login-lock');
  var err = document.getElementById('loginError');
  if (err) err.textContent = '';
}

function updateUserChrome() {
  var u = window.astraMindCurrentUser;
  var bar = document.getElementById('userBar');
  var adminNav = document.getElementById('navAdmin');
  if (bar) {
    bar.style.display = u ? 'flex' : 'none';
    var nameEl = document.getElementById('userDisplayName');
    if (nameEl) nameEl.textContent = u ? (u.display_name || u.username) : '';
    var roleEl = document.getElementById('userRoleBadge');
    if (roleEl) {
      roleEl.textContent = u && u.role === 'admin' ? 'Administrator' : (u && u.role === 'readonly' ? 'Read-only' : 'Member');
      roleEl.className = 'user-role-badge role-' + (u ? u.role : 'member');
    }
  }
  if (adminNav) adminNav.style.display = u && u.role === 'admin' ? '' : 'none';
  var setNav = document.querySelector('.nav-item[data-page="settings"]');
  if (setNav) setNav.style.display = u && u.role === 'admin' ? '' : 'none';
}

function logoutAstraMind() {
  setAstraMindToken('');
  window.astraMindCurrentUser = null;
  window.astraMindAuthReady = false;
  showLoginOverlay();
}

function clearAstraMindLocalAuth() {
  setAstraMindToken('');
  setAstraMindApiKey('');
  window.astraMindCurrentUser = null;
  window.astraMindAuthReady = false;
  var err = document.getElementById('loginError');
  if (err) err.textContent = '';
  if (typeof toast === 'function') toast('Sign ininformation, Password', 'success');
  else alert('Sign ininformation, Sign in');
}

async function initAuth() {
  try {
    var res = await fetch('/api/security/status');
    var data = await res.json();
    if (!data.auth_enabled) {
      window.astraMindAuthReady = true;
      hideLoginOverlay();
      return;
    }
    if (data.authenticated && data.user) {
      window.astraMindCurrentUser = data.user;
      window.astraMindAuthReady = true;
      hideLoginOverlay();
      updateUserChrome();
      if (typeof loadModelSettings === 'function') loadModelSettings();
      return;
    }
    var token = getAstraMindToken();
    if (token) {
      var meRes = await fetch('/api/auth/me', {
        headers: { Authorization: 'Bearer ' + token },
      });
      if (meRes.ok) {
        var me = await meRes.json();
        window.astraMindCurrentUser = me.user;
        window.astraMindAuthReady = true;
        hideLoginOverlay();
        updateUserChrome();
        if (typeof loadModelSettings === 'function') loadModelSettings();
        return;
      }
      setAstraMindToken('');
    }
    var err0 = document.getElementById('loginError');
    if (err0) err0.textContent = '';
    showLoginOverlay();
  } catch (e) {
    showLoginOverlay('connectionservice, confirmAstraMindstart');
  }
}

function bindLoginForm() {
  var form = document.getElementById('loginForm');
  if (!form || form._bound) return;
  form._bound = true;
  form.addEventListener('submit', async function(ev) {
    ev.preventDefault();
    var user = document.getElementById('loginUsername').value.trim();
    var pass = document.getElementById('loginPassword').value;
    var err = document.getElementById('loginError');
    if (!user || !pass) {
      if (err) err.textContent = 'UsernameandPassword';
      return;
    }
    if (err) err.textContent = '';
    setAstraMindToken('');
    try {
      var res = await fetch('/api/auth/login', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ username: user, password: pass }),
      });
      var data = {};
      try { data = await res.json(); } catch (e) { /* ignore */ }
      if (!res.ok) {
        if (err) err.textContent = formatApiDetail(data) || ('Sign infailed (HTTP ' + res.status + ')');
        return;
      }
      if (!data.token) {
        if (err) err.textContent = 'Sign in( token), service';
        return;
      }
      setAstraMindToken(data.token);
      window.astraMindCurrentUser = data.user;
      window.astraMindAuthReady = true;
      window.astraMindJustLoggedIn = true;
      setTimeout(function() { window.astraMindJustLoggedIn = false; }, 3000);
      hideLoginOverlay();
      updateUserChrome();
      if (typeof loadModelSettings === 'function') loadModelSettings();
      if (typeof checkStatus === 'function') checkStatus();
    } catch (e) {
      if (err) err.textContent = 'Network error';
    }
  });
}

// ---- Admin page ----

var _adminUsersCache = [];
var _adminConvCount = 0;

function adminRoleLabel(role) {
  return { admin: 'Administrator', member: 'Member', readonly: 'Read-only' }[role] || role;
}

function adminRoleIcon(role) {
  if (role === 'admin') return '<span class="icon-emoji">🛡️</span><i class="icon-fa fa-solid fa-user-shield"></i>';
  if (role === 'readonly') return '<span class="icon-emoji">👁️</span><i class="icon-fa fa-solid fa-eye"></i>';
  return '<span class="icon-emoji">👤</span><i class="icon-fa fa-solid fa-user"></i>';
}

function updateAdminStats() {
  var users = _adminUsersCache || [];
  var elU = document.getElementById('adminStatUsers');
  var elA = document.getElementById('adminStatActive');
  var elC = document.getElementById('adminStatConvs');
  if (elU) elU.textContent = String(users.length);
  if (elA) elA.textContent = String(users.filter(function(u) { return u.is_active; }).length);
  if (elC) elC.textContent = String(_adminConvCount);
}

function renderAdminUserCard(u) {
  var active = u.is_active;
  var canDelete = u.id !== (window.astraMindCurrentUser && window.astraMindCurrentUser.id);
  return '<div class="admin-user-card">' +
    '<div class="admin-user-card-main">' +
    '<div class="admin-user-avatar">' + adminRoleIcon(u.role) + '</div>' +
    '<div class="admin-user-info">' +
    '<div class="admin-user-name">' + escHtml(u.display_name || u.username) + '</div>' +
    '<div class="admin-user-sub">' +
    '<span class="text-muted">@' + escHtml(u.username) + '</span>' +
    '<span class="admin-role-badge role-' + escHtml(u.role) + '">' + adminRoleLabel(u.role) + '</span>' +
    '<span><span class="admin-status-dot ' + (active ? 'on' : 'off') + '"></span>' +
    (active ? 'enabled' : '') + '</span>' +
    '</div></div></div>' +
    '<div class="admin-user-actions">' +
    '<select data-uid="' + u.id + '" class="admin-role-select" onchange="adminChangeRole(this)" title="role">' +
    ['admin', 'member', 'readonly'].map(function(r) {
      return '<option value="' + r + '"' + (u.role === r ? ' selected' : '') + '>' + adminRoleLabel(r) + '</option>';
    }).join('') +
    '</select>' +
    '<button class="btn btn-sm btn-outline" onclick="adminToggleActive(\'' + u.id + '\',' + (active ? 'false' : 'true') + ')">' +
    (active ? '' : '') + '</button>' +
    '<button class="btn btn-sm btn-outline" onclick="adminResetPassword(\'' + u.id + '\')">Password</button>' +
    (canDelete ?
      '<button class="btn btn-sm btn-danger" onclick="adminDeleteUser(\'' + u.id + '\')">Delete</button>' : '') +
    '</div></div>';
}

function _adminApiError(res, data) {
  if (res.status === 401) return 'Please sign in to open the admin page.';
  if (res.status === 403) return 'administrator permission required';
  return formatApiDetail(data) || ('Load failed (HTTP ' + res.status + ')');
}

async function loadAdminUsers() {
  var box = document.getElementById('adminUserList');
  if (!box) return;
  if (!getAstraMindToken()) {
    box.innerHTML = '<div class="admin-Clear">Sign in as an administrator.</div>';
    return;
  }
  box.innerHTML = '<div class="loading"><div class="spinner"></div>Loading...</div>';
  try {
    var res = await astraMindFetch('/api/admin/users');
    var data = {};
    try { data = await res.json(); } catch (e) { /* ignore */ }
    if (!res.ok) throw new Error(_adminApiError(res, data));
    var users = data.users || [];
    _adminUsersCache = users;
    updateAdminStats();
    var countEl = document.getElementById('adminUserCount');
    if (countEl) countEl.textContent = users.length ? 'total ' + users.length : '';
    if (!users.length) {
      box.innerHTML = '<div class="admin-Clear">No users yet. Create one above.</div>';
      return;
    }
    box.innerHTML = users.map(renderAdminUserCard).join('');
  } catch (e) {
    box.innerHTML = '<div class="admin-Clear">' + escHtml(e.message || 'Load failed') + '</div>';
  }
}

async function adminChangeRole(sel) {
  var uid = sel.getAttribute('data-uid');
  await astraMindFetch('/api/admin/users/' + uid, {
    method: 'PATCH',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ role: sel.value }),
  });
}

async function adminToggleActive(uid, active) {
  await astraMindFetch('/api/admin/users/' + uid, {
    method: 'PATCH',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ is_active: active }),
  });
  loadAdminUsers();
}

async function adminDeleteUser(uid) {
  var u = _adminUsersCache.find(function(x) { return x.id === uid; });
  var name = u ? (u.display_name || u.username) : uid;
  if (!confirm('Delete user "' + name + '"? Conversation records will also be deleted.')) return;
  var res = await astraMindFetch('/api/admin/users/' + uid, { method: 'DELETE' });
  var data = {};
  try { data = await res.json(); } catch (e) { /* ignore */ }
  if (!res.ok) {
    alert(formatApiDetail(data) || 'Delete failed');
    return;
  }
  if (typeof toast === 'function') toast(data.message || 'Deleted', 'success');
  loadAdminUsers();
  loadAdminConversations();
}

async function adminResetPassword(uid) {
  var pw = prompt('Password(at least 6 characters)');
  if (!pw || pw.length < 6) return;
  await astraMindFetch('/api/admin/users/' + uid, {
    method: 'PATCH',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ password: pw }),
  });
  alert('Password updated');
}

async function adminCreateUser() {
  var u = document.getElementById('adminNewUsername').value.trim();
  var p = document.getElementById('adminNewPassword').value;
  var r = document.getElementById('adminNewRole').value;
  var d = document.getElementById('adminNewDisplay').value.trim();
  if (!u || !p) {
    alert('Username and password are required.');
    return;
  }
  if (u.length < 2) {
    alert('Username must be at least 2 characters.');
    return;
  }
  if (p.length < 6) {
    alert('Password must be at least 6 characters.');
    return;
  }
  try {
    var res = await astraMindFetch('/api/admin/users', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ username: u, password: p, role: r, display_name: d || u }),
    });
    var data = {};
    try { data = await res.json(); } catch (e) { /* ignore */ }
    if (!res.ok) {
      if (res.status === 403) {
        alert('Sign in as an administrator to create users.');
        return;
      }
      alert(formatApiDetail(data) || ('creation failed (HTTP ' + res.status + ')'));
      return;
    }
    document.getElementById('adminNewUsername').value = '';
    document.getElementById('adminNewPassword').value = '';
    document.getElementById('adminNewDisplay').value = '';
    if (typeof toast === 'function') {
      toast('User "' + u + '" created', 'success');
    } else {
      alert('User "' + u + '" created');
    }
    loadAdminUsers();
  } catch (e) {
    alert('creation failed: ' + (e.message || 'Network error'));
  }
}

async function loadAdminConversations() {
  var box = document.getElementById('adminConvList');
  if (!box) return;
  if (!getAstraMindToken()) {
    box.innerHTML = '<div class="admin-Clear">Sign in</div>';
    return;
  }
  box.innerHTML = '<div class="loading"><div class="spinner"></div>Loading...</div>';
  var filter = document.getElementById('adminConvUserFilter');
  var q = filter && filter.value ? '?user_id=' + encodeURIComponent(filter.value) : '';
  try {
    var res = await astraMindFetch('/api/admin/conversations' + q);
    var data = {};
    try { data = await res.json(); } catch (e) { /* ignore */ }
    if (!res.ok) throw new Error(_adminApiError(res, data));
    var arr = data.conversations || [];
    if (!filter || !filter.value) {
      _adminConvCount = arr.length;
      updateAdminStats();
    }
    if (!arr.length) {
      box.innerHTML = '<div class="admin-Clear">Conversation records</div>';
      return;
    }
    box.innerHTML = arr.map(function(c) {
      var owner = escHtml(c.owner_display_name || c.owner_username || 'UnknownUser');
      var time = escHtml(c.updated_at || c.created_at || '');
      return '<div class="admin-conv-row" data-cid="' + escHtml(c.id) + '" onclick="adminOpenConv(\'' + c.id + '\')">' +
        '<div class="admin-conv-title">' + escHtml(c.title || 'New Chat') + '</div>' +
        '<div class="admin-conv-meta">' + owner + ' · ' + (c.message_count || 0) + ' messages' +
        (time ? '<br>' + time : '') + '</div></div>';
    }).join('');
  } catch (e) {
    box.innerHTML = '<div class="admin-Clear">' + escHtml(e.message || 'Load failed') + '</div>';
  }
}

function adminPreviewEmptyHtml() {
  return '<div class="admin-preview-scroll"><div class="admin-preview-Clear">' +
    '<div class="big-icon"><span class="icon-emoji">💬</span><i class="icon-fa fa-solid fa-message"></i></div>' +
    '<p>leftitemsChatmessage</p></div></div>';
}

function adminPreviewRoleLabel(role) {
  return role === 'user' ? 'User' : role === 'assistant' ? '' : role;
}

async function adminOpenConv(convId) {
  var panel = document.getElementById('adminConvPreview');
  if (!panel) return;
  document.querySelectorAll('.admin-conv-row').forEach(function(el) {
    el.classList.toggle('active', el.getAttribute('data-cid') === convId);
  });
  panel.innerHTML = '<div class="admin-preview-scroll"><div class="loading"><div class="spinner"></div>Loading...</div></div>';
  try {
    var res = await astraMindFetch('/api/admin/conversations/' + convId);
    var data = await res.json();
    if (!res.ok) throw new Error(data.detail || 'Load failed');
    var msgs = (data.messages || []).slice(-30);
    if (!msgs.length) {
      panel.innerHTML = '<div class="admin-preview-head">' + escHtml(data.title || convId) + '</div>' +
        '<div class="admin-preview-scroll"><div class="admin-Clear">Chatmessage</div></div>';
      return;
    }
    var msgHtml = msgs.map(function(m) {
      var role = m.role || 'assistant';
      return '<div class="admin-preview-msg role-' + escHtml(role) + '">' +
        '<div class="msg-role">' + adminPreviewRoleLabel(role) + '</div>' +
        '<div class="msg-body">' + escHtml(String(m.content || '').slice(0, 2000)) + '</div></div>';
    }).join('');
    panel.innerHTML = '<div class="admin-preview-head">' + escHtml(data.title || convId) +
      ' <span class="text-muted">( ' + msgs.length + ' items, )</span></div>' +
      '<div class="admin-preview-scroll" id="adminPreviewScroll">' + msgHtml + '</div>';
    var scrollEl = document.getElementById('adminPreviewScroll');
    if (scrollEl) scrollEl.scrollTop = scrollEl.scrollHeight;
  } catch (e) {
    panel.innerHTML = '<div class="admin-preview-scroll"><div class="admin-Clear">Load failed</div></div>';
  }
}

function loadAdminPage() {
  loadAdminUsers();
  loadAdminConversations();
  astraMindFetch('/api/admin/conversations').then(function(r) { return r.json(); }).then(function(d) {
    _adminConvCount = (d.conversations || []).length;
    updateAdminStats();
  }).catch(function() {});
  astraMindFetch('/api/admin/users').then(function(r) { return r.json(); }).then(function(d) {
    var sel = document.getElementById('adminConvUserFilter');
    if (!sel) return;
    var users = d.users || [];
    var cur = sel.value;
    sel.innerHTML = '<option value="">All Users</option>' +
      users.map(function(u) {
        return '<option value="' + u.id + '">' + escHtml(u.display_name || u.username) + '</option>';
      }).join('');
    if (cur) sel.value = cur;
  });
  var preview = document.getElementById('adminConvPreview');
  if (preview && !preview.querySelector('.admin-preview-msg') && !preview.querySelector('.admin-preview-head')) {
    preview.innerHTML = adminPreviewEmptyHtml();
  }
}

document.addEventListener('DOMContentLoaded', bindLoginForm);
