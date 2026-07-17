function loadKnowledgeBase() {
  loadKbStats();
  loadKbDocs();
}

function loadKbStats() {
  astraMindFetch('/api/knowledge/stats').then(r => r.json()).then(d => {
    document.querySelector('#kbStats .stat-card:nth-child(1) .number').textContent = d.total_documents || 0;
    document.querySelector('#kbStats .stat-card:nth-child(2) .number').textContent = d.total_chunks || 0;
    document.querySelector('#kbStats .stat-card:nth-child(3) .number').textContent = d.vector_count || 0;
  }).catch(() => {});
}

function loadKbDocs() {
  astraMindFetch('/api/knowledge/documents').then(r => r.json()).then(d => {
    const list = document.getElementById('kbDocList');
    const countEl = document.getElementById('kbDocCount');
    if (countEl) countEl.textContent = (d.documents ? d.documents.length : 0) + ' documents';
    if (!d.documents || d.documents.length === 0) {
      list.innerHTML = '<div class="empty-list">' + _dualIcon('📭', 'fa-inbox') + ' No indexed documents. Enter a file or folder path to start.</div>';
      return;
    }
    list.innerHTML = d.documents.map(doc => `
      <div class="doc-item">
        ${kbMultiSelect ? '<input type="checkbox" class="kb-checkbox" value="' + doc.id + '" style="margin-right:10px;width:16px;height:16px;cursor:pointer;flex-shrink:0">' : ''}
        <span class="doc-icon">${getFileIcon(doc.file_type)}</span>
        <div class="doc-info">
          <div class="doc-name">${escHtml(doc.file_name)}</div>
          <div class="doc-meta">${escHtml(doc.file_path)} · ${doc.chunk_count || 0} chunks · ${doc.indexed_at || ''}</div>
        </div>
        <span class="doc-type">${doc.file_type || 'Unknown'}</span>
        ${kbMultiSelect ? '' : '<button class="btn btn-sm btn-danger" onclick="deleteDoc(\'' + doc.id + '\')">Delete</button>'}
      </div>
    `).join('');
  }).catch(() => {
    document.getElementById('kbDocList').innerHTML = '<div class="empty-list">Load failed</div>';
  });
}

function indexFromInput() {
  const path = document.getElementById('kbPath').value.trim();
  if (!path) { toast('File or folder path', 'error'); return; }

  const btn = document.querySelector('#page-knowledge .btn-primary');
  const cancelBtn = document.getElementById('kbCancelBtn');
  btn.disabled = true;
    btn.textContent = '⏳ Indexing...';
  cancelBtn.style.display = 'inline-flex';

  astraMindFetch('/api/knowledge/index', {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ path, recursive: true })
  }).then(r => r.json()).then(d => {
    if (d.status === 'ok') {
      const count = d.result ? (d.result.chunk_count || d.result.success || 0) : 0;
      toast('✅ Indexing completed. Processed ' + count + ' items', 'success');
      loadKbStats();
      loadKbDocs();
    } else {
      toast('Indexing failed: ' + JSON.stringify(d), 'error');
    }
  }).catch(e => {
    toast('Request failed: ' + e.message, 'error');
  }).finally(() => {
    btn.disabled = false;
    btn.textContent = '📥 Index to knowledge base';
    cancelBtn.style.display = 'none';
  });
}

function cancelIndexing() {
  astraMindFetch('/api/knowledge/cancel', { method: 'POST' })
    .then(r => r.json()).then(d => {
      toast('⏹ Indexing cancelled', 'info');
    }).catch(() => toast('Cancel failed', 'error'));
}

function deleteDoc(docId) {
  showDangerConfirm('Delete knowledge-base document', 'Delete this document from the knowledge base?', function() {
    astraMindFetch('/api/knowledge/document/' + docId, { method: 'DELETE' })
      .then(r => r.json()).then(d => {
        toast('Document deleted', 'success');
        loadKbDocs();
        loadKbStats();
      }).catch(e => toast('Delete failed', 'error'));
  });
}

// === Knowledge-base multi-select delete ===
var kbMultiSelect = false;

function toggleKbMultiSelect() {
  kbMultiSelect = !kbMultiSelect;
  document.getElementById('kbToolbar').style.display = kbMultiSelect ? 'flex' : 'none';
  document.getElementById('kbMultiBtn').innerHTML = (kbMultiSelect ? _dualIcon('☑', 'fa-square-check') + ' Cancel' : _dualIcon('☑', 'fa-square-check') + ' Multi-select');
  loadKbDocs();
}

function selectAllKbDocs() {
  var cbs = document.querySelectorAll('.kb-checkbox');
  var allChecked = cbs.length > 0;
  for (var i = 0; i < cbs.length; i++) { if (!cbs[i].checked) { allChecked = false; break; } }
  for (var i = 0; i < cbs.length; i++) { cbs[i].checked = !allChecked; }
}

function getSelectedKbIds() {
  var ids = [];
  var cbs = document.querySelectorAll('.kb-checkbox:checked');
  for (var i = 0; i < cbs.length; i++) { ids.push(cbs[i].value); }
  return ids;
}

function deleteSelectedKbDocs() {
  var ids = getSelectedKbIds();
  if (ids.length === 0) { showAlert('Prompt', 'Select at least one document to delete.'); return; }
  showDangerConfirm('Delete documents', 'Delete ' + ids.length + ' selected documents?', function() {
    Promise.all(ids.map(function(id) {
      return astraMindFetch('/api/knowledge/document/' + id, { method: 'DELETE' });
    })).then(function() {
      toast('Deleted ' + ids.length + ' documents', 'success');
      loadKbDocs();
      loadKbStats();
    }).catch(function(){ showAlert('Error', 'Delete failed'); });
  });
}

function clearAllKnowledge() {
  showDangerConfirm('Clear knowledge base', 'Clear the knowledge base?\nIndexed documents and vector data will be deleted.', function() {
    showDangerConfirm('Confirm again', 'This operation cannot be undone. Clear all knowledge-base data?', function() {
      astraMindFetch('/api/knowledge/clear', { method: 'POST' })
        .then(r => r.json()).then(d => {
          toast('Knowledge base cleared (' + (d.count || 0) + ' documents)', 'success');
          loadKbDocs();
          loadKbStats();
        }).catch(e => toast('Clear failed: ' + e.message, 'error'));
    });
  });
}

function searchKnowledge() {
  const input = document.getElementById('kbSearch');
  const pathInput = document.getElementById('kbPath');

  if (input.style.display === 'none') {
    input.style.display = 'block';
    input.focus();
    return;
  }

  const q = input.value.trim();
  if (!q) { input.style.display = 'none'; return; }

  astraMindFetch('/api/knowledge/search?query=' + encodeURIComponent(q) + '&n=10')
    .then(r => r.json()).then(d => {
      const list = document.getElementById('kbDocList');
      if (!d.results || d.results.length === 0) {
        list.innerHTML = '<div class="empty-list">No related content found.</div>';
        return;
      }
      list.innerHTML = '<div style="margin-bottom:12px;font-size:14px;color:var(--text-secondary)">🔍 Search: "' + escHtml(q) + '" · ' + d.total + ' results</div>';
      list.innerHTML += d.results.map(r => `
        <div class="doc-item" style="flex-direction:column;align-items:stretch">
          <div style="display:flex;align-items:center;gap:8px;width:100%">
            <span>${getFileIcon('.' + (r.source.split('.').pop() || 'txt'))}</span>
            <span style="font-weight:600;font-size:13px">${escHtml(r.source)}</span>
            <span style="font-size:11px;color:var(--text-secondary)">Relevance: ${(1 - r.score).toFixed(2)}</span>
          </div>
          <div style="font-size:13px;color:var(--text-secondary);margin-top:4px;line-height:1.5">${escHtml(r.content)}</div>
        </div>
      `).join('');
      input.style.display = 'none';
      input.value = '';
    }).catch(() => toast('failed', 'error'));
}

// ================================================================
// Team Files
// ================================================================
var fbMode = 'workspace';
var fbCurrentPath = '';
var fbCurrentAbsPath = '';
var fbCanWrite = false;
var fbRoots = [];

function fbRootIcon(id) {
  if (id === 'shared') return _dualIcon('🌐', 'fa-users');
  if (id === 'mine') return _dualIcon('👤', 'fa-user');
  if (id === 'users') return _dualIcon('👥', 'fa-users-gear');
  return _dualIcon('💾', 'fa-hard-drive');
}

function fbRootDesc(id) {
  if (id === 'shared') return 'Shared access';
  if (id === 'mine') return 'Administrator';
  if (id === 'users') return 'Administrator';
  return '';
}

function renderFbRoots(roots) {
  var div = document.getElementById('fbRoots');
  if (!div) return;
  if (!roots || !roots.length) {
    div.innerHTML = '';
    return;
  }
  div.innerHTML = roots.map(function(r) {
    return '<button type="button" class="fb-root-btn" data-path="' + escHtml(r.path) + '" data-id="' + escHtml(r.id || '') + '">' +
      fbRootIcon(r.id) + ' <span><span>' + escHtml(r.name) + '</span>' +
      '<span class="root-desc">' + escHtml(fbRootDesc(r.id)) + '</span></span></button>';
  }).join('');
  div.onclick = function(e) {
    var btn = e.target.closest('.fb-root-btn');
    if (!btn) return;
    document.querySelectorAll('.fb-root-btn').forEach(function(b) { b.classList.remove('active'); });
    btn.classList.add('active');
    listFiles(btn.getAttribute('data-path'));
  };
}

function updateFbActions(canUpload) {
  var up = document.getElementById('fbUploadBtn');
  var mk = document.getElementById('fbMkdirBtn');
  var show = fbMode === 'workspace' && fbCanWrite && fbCurrentAbsPath;
  if (up) up.style.display = show && canUpload ? '' : 'none';
  if (mk) mk.style.display = show ? '' : 'none';
}

function loadDrives() {
  if (!getAstraMindToken() && window.astraMindAuthReady !== true) {
    var items = document.getElementById('fbItems');
    if (items) items.innerHTML = '<div class="empty-list">Sign inUseTeam Files</div>';
    return;
  }
  astraMindFetch('/api/files/roots').then(function(r) {
    if (!r.ok) {
      return r.json().then(function(d) {
        throw new Error(d.detail || ('HTTP ' + r.status));
      }).catch(function() { throw new Error('HTTP ' + r.status); });
    }
    return r.json();
  }).then(function(d) {
    fbMode = d.mode || 'workspace';
    fbRoots = d.roots || [];
    renderFbRoots(fbRoots);
    if (fbRoots.length) {
      var first = document.querySelector('.fb-root-btn');
      if (first) first.classList.add('active');
      listFiles(fbRoots[0].path);
    } else {
      return astraMindFetch('/api/files/drives').then(function(r2) { return r2.json(); }).then(function(legacy) {
        fbMode = legacy.mode || 'legacy';
        fbRoots = (legacy.drives || []).map(function(drv) {
          return { id: 'legacy', name: drv.name, path: drv.path };
        });
        renderFbRoots(fbRoots);
        if (fbRoots.length) listFiles(fbRoots[0].path);
      });
    }
  }).catch(function(e) {
    var msg = (e && e.message) ? e.message : 'Load failed';
    if (msg.indexOf('401') >= 0) msg = 'Please sign in again.';
    document.getElementById('fbPath').textContent = '—';
    document.getElementById('fbItems').innerHTML = '<div class="empty-list">' + escHtml(msg) + '</div>';
  });
}

function listFiles(path) {
  fbCurrentAbsPath = path;
  document.getElementById('fbPath').textContent = 'Loading...';
  document.getElementById('fbItems').innerHTML = '<div class="loading"><div class="spinner"></div>Loading...</div>';

  astraMindFetch('/api/files/list?path=' + encodeURIComponent(path))
    .then(function(r) {
      if (!r.ok) return r.json().then(function(err) { throw new Error(err.detail || ('HTTP ' + r.status)); });
      return r.json();
    })
    .then(function(d) {
      fbMode = d.mode || fbMode;
      fbCanWrite = !!d.can_write;
      fbCurrentPath = d.display_path || d.path;
      document.getElementById('fbPath').textContent = fbCurrentPath;
      updateFbActions(!!d.can_Upload);

      var items = document.getElementById('fbItems');
      items.innerHTML = '';

      if (d.parent) {
        var up = document.createElement('div');
        up.className = 'fb-item';
        up.innerHTML = '<span class="item-icon">' + _dualIcon('📂', 'fa-folder-open') + '</span><span class="item-name" style="font-weight:600">.. Return</span>';
        up.onclick = function() { listFiles(d.parent); };
        items.appendChild(up);
      }

      (d.items || []).forEach(function(item) {
        var div = document.createElement('div');
        div.className = 'fb-item';
        div.setAttribute('data-path', item.path);
        div.setAttribute('data-dir', item.is_dir ? '1' : '0');
        if (item.is_supported) div.setAttribute('data-indexable', '1');
        var icon = item.is_dir ? _dualIcon('📁', 'fa-folder') : getFileIcon(item.ext);
        var size = item.is_dir ? '' : item.size_str;
        var showName = item.name;

        var html = '<span class="item-icon">' + icon + '</span>';
        if (item.is_dir) {
          html += '<span class="item-name">' + escHtml(showName) + '</span>';
          html += '<span class="item-meta">' + (item.modified || '') + '</span>';
        } else {
          html += '<span class="item-name">' + escHtml(showName) + '</span>';
          html += '<span class="item-meta">' + size + ' · ' + (item.modified || '') + '</span>';
          if (item.is_supported) {
            html += '<button class="index-btn">+ </button>';
          }
        }
        div.innerHTML = html;

        div.onclick = function(e) {
          var btn = e.target.closest('.index-btn');
          if (btn) {
            e.stopPropagation();
            quickIndex(this.getAttribute('data-path'));
            return;
          }
          if (this.getAttribute('data-dir') === '1') {
            listFiles(this.getAttribute('data-path'));
          }
        };
        div.ondblclick = function(e) {
          if (e.target.closest('.index-btn')) return;
          if (this.getAttribute('data-dir') === '0') {
            var fp = this.getAttribute('data-path');
            var fname = fp.split(/[/\\]/).pop();
            showConfirm('openFile', 'inserviceprogramopen: \n\n' + fname, function() {
              openLocalFile(fp);
            });
          }
        };
        items.appendChild(div);
      });

      if (!(d.items || []).length && !d.parent) {
        items.innerHTML = '<div class="empty-list">FolderClear, Upload File</div>';
      }
    })
    .catch(function(e) {
      document.getElementById('fbItems').innerHTML = '<div class="empty-list">❌ ' + escHtml(e.message || 'Load failed') + '</div>';
      updateFbActions(false);
    });
}

function goUpDir() {
  if (!fbCurrentAbsPath) {
    loadDrives();
    return;
  }
  astraMindFetch('/api/files/list?path=' + encodeURIComponent(fbCurrentAbsPath))
    .then(function(r) { return r.json(); })
    .then(function(d) {
      if (d.parent) {
        listFiles(d.parent);
      } else {
        document.querySelectorAll('.fb-root-btn').forEach(function(b) { b.classList.remove('active'); });
        loadDrives();
      }
    })
    .catch(function() { loadDrives(); });
}

function refreshFiles() {
  if (fbCurrentAbsPath) listFiles(fbCurrentAbsPath);
  else loadDrives();
}

function triggerFbUpload() {
  var inp = document.getElementById('fbUploadInput');
  if (inp) inp.click();
}

function onFbUploadPick(input) {
  if (!input.files || !input.files.length || !fbCurrentAbsPath) return;
  var files = Array.from(input.files);
  input.value = '';
  var idx = 0;
  function next() {
    if (idx >= files.length) {
      refreshFiles();
      return;
    }
    var f = files[idx++];
    var fd = new FormData();
    fd.append('file', f);
    astraMindFetch('/api/files/Upload?path=' + encodeURIComponent(fbCurrentAbsPath), {
      method: 'POST',
      body: fd,
    }).then(function(r) { return r.json(); }).then(function(d) {
      if (d.status === 'ok') toast('Upload: ' + (d.file_name || f.name), 'success');
      else toast('Upload failed', 'error');
      next();
    }).catch(function(e) {
      toast('Upload failed: ' + (e.message || ''), 'error');
      next();
    });
  }
  toast('inUpload ' + files.length + ' filesAsk a question about the selected data source...', 'info');
  next();
}

function fbCreateFolder() {
  if (!fbCurrentAbsPath) return;
  var name = prompt('Foldername');
  if (!name || !name.trim()) return;
  astraMindFetch('/api/files/mkdir', {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ path: fbCurrentAbsPath, name: name.trim() }),
  }).then(function(r) {
    if (!r.ok) return r.json().then(function(d) { throw new Error(d.detail || 'creation failed'); });
    return r.json();
  }).then(function() {
    toast('Folder created', 'success');
    refreshFiles();
  }).catch(function(e) {
    toast(e.message || 'creation failed', 'error');
  });
}

function openLocalFile(filePath) {
  astraMindFetch('/api/files/open?path=' + encodeURIComponent(filePath), { method: 'POST' })
    .then(r => r.json()).then(d => {
      if (d.status === 'ok') toast('opened: ' + filePath.split('\\').pop(), 'success');
    }).catch(e => toast('open failed: ' + e.message, 'error'));
}

function quickIndex(filePath) {
  astraMindFetch('/api/knowledge/index', {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ path: filePath, recursive: false })
  }).then(r => r.json()).then(d => {
    if (d.status === 'ok') toast('✅ Index to knowledge base', 'success');
    else toast('indexing failed: ' + (d.message || d.detail || ''), 'error');
  }).catch(e => toast('indexing failed: ' + e.message, 'error'));
}
function loadThinkingSetting() {
  var enabled = localStorage.getItem('astramind_show_thinking');
  if (enabled === null) enabled = 'true';
  document.getElementById('setShowThinking').checked = enabled === 'true';
  updateThinkingToggleUI();
}
function saveThinkingSetting() {
  var checked = document.getElementById('setShowThinking').checked;
  localStorage.setItem('astramind_show_thinking', checked ? 'true' : 'false');
  updateThinkingToggleUI();
}
function updateThinkingToggleUI() {
  var on = document.getElementById('setShowThinking').checked;
  document.getElementById('thinkingToggleTrack').style.background = on ? 'var(--primary)' : '#ccc';
  document.getElementById('thinkingToggleThumb').style.transform = on ? 'translateX(20px)' : 'none';
}
function isShowThinking() {
  return localStorage.getItem('astramind_show_thinking') !== 'false';
}

/* ===== Icon themeswitch ===== */
function applyIconTheme(theme) {
  if (theme === 'fa') {
    document.body.classList.add('theme-fa');
  } else {
    document.body.classList.remove('theme-fa');
  }
  localStorage.setItem('astramind_icon_theme', theme);
  if (window.astraMindCurrentUser && window.astraMindAuthReady && typeof astraMindFetch === 'function') {
    astraMindFetch('/api/settings', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ settings: { icon_theme: theme } }),
    }).catch(function () {});
  }
}
function loadIconTheme() {
  var theme = localStorage.getItem('astramind_icon_theme') || 'emoji';
  document.getElementById('setIconTheme').value = theme;
  applyIconTheme(theme);
}

function toggleModelType() {
  var t = document.getElementById('setModelType').value;
  document.getElementById('ollamaSettings').style.display = t === 'ollama' ? '' : 'none';
  document.getElementById('openaiSettings').style.display = t === 'openai' ? '' : 'none';
}

function saveAstraMindApiKey() {
  var el = document.getElementById('setAstraMindApiKey');
  if (!el) return;
  setAstraMindApiKey(el.value.trim());
  toast('Shared access key saved in this browser.', 'success');
  loadSecurityStatus();
}

function loadSecurityStatus() {
  var hint = document.getElementById('securityStatusHint');
  if (!hint) return;
  var headers = {};
  var token = getAstraMindToken();
  if (token) headers['Authorization'] = 'Bearer ' + token;
  fetch('/api/security/status', { headers: headers }).then(function(r) { return r.json(); }).then(function(d) {
    if (!d.auth_enabled) {
      hint.textContent = 'service';
      hint.style.color = '';
      return;
    }
    if (d.user && d.user.username) {
      hint.textContent = 'signed in:' + (d.user.display_name || d.user.username) +
        (d.user.role === 'admin' ? '(Administrator)' : '');
      hint.style.color = '#27ae60';
      return;
    }
    if (window.astraMindCurrentUser) {
      hint.textContent = 'signed in:' + (window.astraMindCurrentUser.display_name || window.astraMindCurrentUser.username);
      hint.style.color = '#27ae60';
      return;
    }
    hint.textContent = 'Sign in(UseSign in; API Key Calls)';
    hint.style.color = '#e67e22';
  }).catch(function() { hint.textContent = ''; });
}

var _AUDIT_TYPE_LABELS = { tool_call: 'Tool calls', file_access: 'File access' };

function loadAuditLogs() {
  var tbody = document.getElementById('auditLogBody');
  var hint = document.getElementById('auditLoadHint');
  var typeEl = document.getElementById('auditEventType');
  var limitEl = document.getElementById('auditLimit');
  if (!tbody) return;

  var eventType = typeEl ? typeEl.value : '';
  var limit = limitEl ? parseInt(limitEl.value, 10) || 100 : 100;
  var url = '/api/security/audit/logs?limit=' + limit + '&offset=0';
  if (eventType) url += '&event_type=' + encodeURIComponent(eventType);

  if (hint) hint.textContent = 'Loading...';
  tbody.innerHTML = '<tr><td colspan="5" style="text-align:center;color:var(--text-secondary);padding:20px">Loading...</td></tr>';

  astraMindFetch(url)
    .then(function(r) {
      if (!r.ok) {
        return r.json().then(function(d) {
          throw new Error(d.detail || ('HTTP ' + r.status));
        }).catch(function() {
          throw new Error('HTTP ' + r.status);
        });
      }
      return r.json();
    })
    .then(function(d) {
      var Events = d.Events || [];
      if (hint) hint.textContent = 'total ' + Events.length + ' items()';
      if (!Events.length) {
        tbody.innerHTML = '<tr><td colspan="5" style="text-align:center;color:var(--text-secondary);padding:24px"></td></tr>';
        return;
      }
      tbody.innerHTML = Events.map(function(ev) {
        var typeLabel = _AUDIT_TYPE_LABELS[ev.event_type] || ev.event_type || '—';
        var toolOrAction = ev.tool_name || ev.action || '—';
        var detailParts = [];
        if (ev.path) detailParts.push(ev.path);
        else if (ev.detail) detailParts.push(String(ev.detail).slice(0, 200));
        if (ev.session_id) {
          var sid = String(ev.session_id);
          if (sid.length > 12) sid = sid.slice(0, 12) + 'Ask a question about the selected data source...';
          detailParts.push('session:' + sid);
        }
        var detailPlain = detailParts.join(' · ') || '—';
        var detail = escHtml(detailPlain);
        var statusCls = (ev.status === 'ok') ? 'audit-status-ok' : 'audit-status-error';
        var statusText = ev.status === 'ok' ? 'Success' : (ev.status || '—');
        return '<tr>' +
          '<td>' + escHtml(ev.created_at || '—') + '</td>' +
          '<td><span class="audit-type-badge">' + escHtml(typeLabel) + '</span></td>' +
          '<td title="' + escHtml(toolOrAction) + '">' + escHtml(toolOrAction) + '</td>' +
          '<td class="audit-detail-cell" title="' + escHtml(detailPlain) + '">' + detail + '</td>' +
          '<td class="' + statusCls + '">' + escHtml(statusText) + '</td>' +
          '</tr>';
      }).join('');
    })
    .catch(function(e) {
      if (hint) hint.textContent = '';
      tbody.innerHTML = '<tr><td colspan="5" style="text-align:center;color:var(--danger);padding:20px">Load failed: ' + escHtml(e.message || '') + '</td></tr>';
    });
}

function loadModelSettings() {
  var keyEl = document.getElementById('setAstraMindApiKey');
  if (keyEl) keyEl.value = getAstraMindApiKey();
  loadSecurityStatus();
  loadAuditLogs();
  astraMindFetch('/api/settings').then(r => r.json()).then(d => {
    var s = d.db_settings || {};
    if (s.model_type) document.getElementById('setModelType').value = s.model_type;
    if (s.ollama_url) document.getElementById('setOllamaUrl').value = s.ollama_url;
    if (s.chat_model) document.getElementById('setChatModel').value = s.chat_model;
    if (s.openai_base_url) document.getElementById('setOpenaiUrl').value = s.openai_base_url;
    var keyInput = document.getElementById('setOpenaiKey');
    if (keyInput) {
      if (s.openai_api_key) keyInput.value = s.openai_api_key;
      keyInput.placeholder = s.openai_api_key_configured
        ? 'configuration(Clear, Write .env)'
        : 'sk-...';
    }
    if (s.openai_model) document.getElementById('setOpenaiModel').value = s.openai_model;
    if (s.embed_model) document.getElementById('setEmbedModel').value = s.embed_model;
    if (s.chunk_size) document.getElementById('setChunkSize').value = s.chunk_size;
    if (s.chunk_overlap) document.getElementById('setOverlap').value = s.chunk_overlap;
    if (s.top_k) document.getElementById('setTopK').value = s.top_k;
    var ac = document.getElementById('setAutoCompact');
    if (ac) ac.checked = s.context_auto_compact_enabled !== false && s.context_auto_compact_enabled !== 'false';
    var pt = document.getElementById('setPruneTools');
    if (pt) pt.checked = s.context_prune_tool_results !== false && s.context_prune_tool_results !== 'false';
    var th = document.getElementById('setCompactThreshold');
    if (th && s.context_auto_compact_threshold) th.value = s.context_auto_compact_threshold;
    var mcpTa = document.getElementById('setMcpDirs');
    if (mcpTa && s.mcp_filesystem_dirs) mcpTa.value = s.mcp_filesystem_dirs;
    var mik = document.getElementById('setMcpIncludeKnowledge');
    if (mik) mik.checked = s.mcp_include_knowledge !== false && s.mcp_include_knowledge !== 'false';
    var mid = document.getElementById('setMcpIncludeData');
    if (mid) mid.checked = s.mcp_include_data !== false && s.mcp_include_data !== 'false';
    if (s.icon_theme) applyIconTheme(s.icon_theme);
    var mcpHint = document.getElementById('setMcpResolvedHint');
    if (mcpHint && s.mcp_resolved_dirs && s.mcp_resolved_dirs.length) {
      mcpHint.textContent = s.mcp_resolved_dirs.join(' · ');
    }
    toggleModelType();
  }).catch(function(){});
}

function _applyMcpReloadResponse(d) {
  var hint = document.getElementById('setMcpResolvedHint');
  if (hint && d.filesystem_dirs && d.filesystem_dirs.length) {
    hint.textContent = d.filesystem_dirs.join(' · ');
  }
  toast(d.message || 'MCP connection', 'success');
}

function reloadMcpFilesystem() {
  var btn = document.querySelector('button[onclick="reloadMcpFilesystem()"]');
  var prevText = btn ? btn.textContent : '';
  if (btn) {
    btn.disabled = true;
    btn.textContent = 'Reloading MCP directories...';
  }
  function tryReload(url) {
    return astraMindFetch(url, { method: 'POST' }).then(function(r) {
      if (!r.ok) throw new Error('HTTP ' + r.status);
      return r.json();
    });
  }
  tryReload('/api/mcp/reload')
    .catch(function() { return tryReload('/api/mcp/servers'); })
    .then(_applyMcpReloadResponse)
    .catch(function(e) {
      var msg = String(e.message || e);
      if (msg.indexOf('404') >= 0) {
        toast('Failed: restart AstraMind, then apply MCP directories again.', 'error');
      } else {
        toast('failed: ' + msg, 'error');
      }
    })
    .finally(function() {
      if (btn) {
        btn.disabled = false;
        btn.textContent = prevText || 'Apply MCP directories';
      }
    });
}

function testModelConn() {
  var btn = document.getElementById('testModelBtn');
  var result = document.getElementById('testModelResult');
  btn.disabled = true;
  btn.textContent = '⏳ testing...';
  result.textContent = '';
  result.style.color = '#999';

  var modelType = document.getElementById('setModelType').value;
  var baseUrl, apiKey, model;
  if (modelType === 'ollama') {
    baseUrl = document.getElementById('setOllamaUrl').value;
    model = document.getElementById('setChatModel').value;
    apiKey = '';
  } else {
    baseUrl = document.getElementById('setOpenaiUrl').value;
    apiKey = document.getElementById('setOpenaiKey').value;
    model = document.getElementById('setOpenaiModel').value;
  }

  astraMindFetch('/api/models/test', {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ model_type: modelType, base_url: baseUrl, api_key: apiKey, model: model })
  }).then(function(r){ return r.json(); }).then(function(d){
    result.textContent = d.message || (d.status === 'ok' ? 'connection succeeded' : 'Connection failed');
    result.style.color = d.status === 'ok' ? '#27ae60' : '#e74c3c';
  }).catch(function(e){
    result.textContent = '❌ Request failed: ' + e.message;
    result.style.color = '#e74c3c';
  }).finally(function(){
    btn.disabled = false;
    btn.textContent = '🔄 test model connection';
  });
}

function saveSettings() {
  const settings = {
    model_type: document.getElementById('setModelType').value,
    ollama_url: document.getElementById('setOllamaUrl').value,
    chat_model: document.getElementById('setChatModel').value,
    openai_base_url: document.getElementById('setOpenaiUrl').value,
    openai_api_key: document.getElementById('setOpenaiKey').value,
    openai_model: document.getElementById('setOpenaiModel').value,
    embed_model: document.getElementById('setEmbedModel').value,
    chunk_size: document.getElementById('setChunkSize').value,
    chunk_overlap: document.getElementById('setOverlap').value,
    top_k: document.getElementById('setTopK').value,
    context_auto_compact_enabled: document.getElementById('setAutoCompact') ? document.getElementById('setAutoCompact').checked : true,
    context_auto_compact_threshold: document.getElementById('setCompactThreshold') ? document.getElementById('setCompactThreshold').value : '60000',
    context_prune_tool_results: document.getElementById('setPruneTools') ? document.getElementById('setPruneTools').checked : true,
    mcp_filesystem_dirs: document.getElementById('setMcpDirs') ? document.getElementById('setMcpDirs').value : '',
    mcp_include_knowledge: document.getElementById('setMcpIncludeKnowledge') ? document.getElementById('setMcpIncludeKnowledge').checked : true,
    mcp_include_data: document.getElementById('setMcpIncludeData') ? document.getElementById('setMcpIncludeData').checked : true,
    icon_theme: document.getElementById('setIconTheme') ? document.getElementById('setIconTheme').value : 'emoji',
  };

  astraMindFetch('/api/settings', {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ settings })
  }).then(function(r) {
    if (!r.ok) {
      return r.json().then(function(d) {
        throw new Error(d.detail || ('HTTP ' + r.status));
      }).catch(function() {
        throw new Error('HTTP ' + r.status);
      });
    }
    return r.json();
  }).then(function(d) {
    toast(d.message || 'SettingsSaved, serviceChat', 'success');
  }).catch(function(e) {
    toast('Save failed: ' + (e.message || 'Unknown error'), 'error');
  });
}

/* ===== WeComconfiguration ===== */
function loadWorkConfig() {
  astraMindFetch('/api/settings').then(function(r){return r.json()}).then(function(d){
    var s = d.db_settings || {};
    if (s.work_corp_id) document.getElementById('workCorpId').value = s.work_corp_id;
    if (s.work_agent_id) document.getElementById('workAgentId').value = s.work_agent_id;
    if (s.work_secret) document.getElementById('workSecret').value = s.work_secret;
    var url = window.location.origin + '/api/work/Callsback';
    var el = document.getElementById('workCallbackUrl');
    if (el) el.textContent = url;
  }).catch(function(){});
}
function saveWorkConfig() {
  var c = document.getElementById('workCorpId').value.trim();
  var a = document.getElementById('workAgentId').value.trim();
  var s = document.getElementById('workSecret').value.trim();
  if (!c || !s) { toast(' CorpID and Secret', 'error'); return; }
  astraMindFetch('/api/settings', {
    method: 'POST', headers: {'Content-Type':'application/json'},
    body: JSON.stringify({settings:{work_corp_id:c, work_agent_id:a, work_secret:s}})
  }).then(function(){toast('WeComconfiguration saved','success')}).catch(function(){toast('Save failed','error')});
}
function testWorkConn() {
  var c = document.getElementById('workCorpId').value.trim();
  var a = document.getElementById('workAgentId').value.trim();
  var s = document.getElementById('workSecret').value.trim();
  if (!c || !s) { toast(' CorpID and Secret', 'error'); return; }
  var btn = document.querySelector('#page-settings .btn-primary');
  var r = document.getElementById('workTestResult');
  btn.disabled = true; r.textContent = 'testing...'; r.style.color = '#999';
  astraMindFetch('/api/settings', {
    method: 'POST', headers: {'Content-Type':'application/json'},
    body: JSON.stringify({settings:{work_corp_id:c, work_agent_id:a, work_secret:s}})
  }).then(function(){return astraMindFetch('/api/work/status')})
   .then(function(r){return r.json()}).then(function(d){
    if (d.connected) { r.textContent = '✅ ' + (d.message||'connection succeeded'); r.style.color = '#27ae60'; }
    else { r.textContent = '❌ ' + (d.message||'Connection failed'); r.style.color = '#e74c3c'; }
  }).catch(function(e){ r.textContent = '❌ ' + e.message; r.style.color = '#e74c3c'; })
   .finally(function(){ btn.disabled = false; });
}

// ================================================================
function switchDbTab(tab) {
  document.querySelectorAll('.db-tab').forEach(function(t){t.style.borderBottom='2px solid transparent';t.style.color='var(--text-secondary)';t.style.fontWeight='400';t.classList.remove('active');});
  document.querySelectorAll('.db-panel').forEach(function(p){p.style.display='none';});
  var btn = document.querySelector('.db-tab[data-dbtab="'+tab+'"]');
  if (btn) { btn.style.borderBottom='2px solid var(--primary)'; btn.style.color='var(--primary)'; btn.style.fontWeight='600'; btn.classList.add('active'); }
  var panel = document.getElementById('dbpanel-'+tab);
  if (panel) panel.style.display='block';
  if (tab === 'sources') loadDbConfigs();
  if (tab === 'query') loadDbConfigSelect();
}

function loadDbConfigs() {
  var list = document.getElementById('dbConfigList');
  if (!list) return;
  list.innerHTML = '<div style="grid-column:1/-1;text-align:center;padding:40px"><div class="spinner"></div></div>';
  astraMindFetch('/api/database/configs').then(function(r){return r.json()}).then(function(data){
    var configs = data.configs || [];
    if (!configs.length) { list.innerHTML = '<div style="grid-column:1/-1;padding:60px 0;text-align:center;color:var(--text-secondary);font-size:14px">No data sources yet. Add one above.</div>'; return; }
    var html = '';
    configs.forEach(function(c){
      html += '<div class="db-config-card">';
      html += '<div class="dcc-header"><div><span class="dcc-name">'+escHtml(c.name)+'</span> <span class="dcc-type">'+(c.db_type==='mysql'?'MySQL':'PostgreSQL')+'</span></div>';
      html += '<button class="btn btn-sm btn-outline" onclick="deleteDbConfig('+c.id+')" style="color:var(--danger)">'+_dualIcon('🗑️','fa-trash-can')+'</button></div>';
      html += '<div class="dcc-info">'+escHtml(c.host)+':'+c.port+' / '+escHtml(c.database_name)+'  —  '+escHtml(c.username)+'</div>';
      html += '<div class="dcc-actions">';
      html += '<button class="btn btn-sm btn-outline" onclick="testDbConfig('+c.id+')">'+_dualIcon('🔌','fa-plug')+' Test connection</button>';
      html += '<button class="btn btn-sm btn-outline" onclick="scanDbConfig('+c.id+')">'+_dualIcon('📡','fa-satellite-dish')+' Table</button>';
      html += '<button class="btn btn-sm btn-outline" onclick="showTableMeta('+c.id+')">'+_dualIcon('📋','fa-clipboard-list')+' TableAdmin</button>';
      html += '</div><div id="dbMsg_'+c.id+'" style="font-size:12px;margin-top:6px"></div></div>';
    });
    list.innerHTML = html;
  }).catch(function(e){ list.innerHTML = '<div style="color:var(--danger);padding:20px">Load failed: '+e.message+'</div>'; });
}

function showDbConfigForm(editId) {
  var body = '<div style="margin-bottom:12px"><label style="font-size:13px;font-weight:500;display:block;margin-bottom:4px">Name</label><input id="fld_name" style="width:100%;padding:10px;border:1px solid var(--border);border-radius:6px;font-size:14px;box-sizing:border-box"></div>';
  body += '<div style="margin-bottom:12px"><label style="font-size:13px;font-weight:500;display:block;margin-bottom:4px">Type</label><select id="fld_db_type" style="width:100%;padding:10px;border:1px solid var(--border);border-radius:6px;font-size:14px"><option value="mysql">MySQL</option><option value="postgresql">PostgreSQL</option></select></div>';
  body += '<div style="margin-bottom:12px"><label style="font-size:13px;font-weight:500;display:block;margin-bottom:4px">Host address</label><input id="fld_host" value="localhost" style="width:100%;padding:10px;border:1px solid var(--border);border-radius:6px;font-size:14px;box-sizing:border-box"></div>';
  body += '<div style="margin-bottom:12px"><label style="font-size:13px;font-weight:500;display:block;margin-bottom:4px">Port</label><input id="fld_port" value="3306" style="width:100%;padding:10px;border:1px solid var(--border);border-radius:6px;font-size:14px;box-sizing:border-box"></div>';
  body += '<div style="margin-bottom:12px"><label style="font-size:13px;font-weight:500;display:block;margin-bottom:4px">Database name</label><input id="fld_database_name" style="width:100%;padding:10px;border:1px solid var(--border);border-radius:6px;font-size:14px;box-sizing:border-box"></div>';
  body += '<div style="margin-bottom:12px"><label style="font-size:13px;font-weight:500;display:block;margin-bottom:4px">Username</label><input id="fld_username" style="width:100%;padding:10px;border:1px solid var(--border);border-radius:6px;font-size:14px;box-sizing:border-box"></div>';
  body += '<div style="margin-bottom:12px"><label style="font-size:13px;font-weight:500;display:block;margin-bottom:4px">Password</label><input id="fld_password" type="password" style="width:100%;padding:10px;border:1px solid var(--border);border-radius:6px;font-size:14px;box-sizing:border-box"></div>';
  showDialog(editId ? 'Edit data source' : 'Add data source', body+'<div style="display:flex;gap:8px;margin-top:4px"><button class="btn btn-primary" onclick="saveDbConfigFromForm('+(editId||'null')+')">💾 Save</button><button class="btn btn-outline" onclick="closeDialog()">Cancel</button></div>');
  if (editId) {
    astraMindFetch('/api/database/configs/'+editId).then(function(r){return r.json()}).then(function(d){
      var cfg = d.config||{};
      ['name','host','database_name','username'].forEach(function(k){var el=document.getElementById('fld_'+k);if(el&&cfg[k])el.value=cfg[k];});
      var p=document.getElementById('fld_port');if(p&&cfg.port)p.value=cfg.port;
      var t=document.getElementById('fld_db_type');if(t&&cfg.db_type)t.value=cfg.db_type;
    }).catch(function(){});
  }
}

function saveDbConfigFromForm(editId) {
  var data={};['name','db_type','host','port','database_name','username','password'].forEach(function(k){var el=document.getElementById('fld_'+k);if(el)data[k]=el.value;});
  if(!data.name||!data.host||!data.database_name){alert('Required fields are missing.');return;}
  var url=editId?'/api/database/configs/'+editId:'/api/database/configs';
  var method=editId?'PUT':'POST';
  astraMindFetch(url,{method:method,headers:{'Content-Type':'application/json'},body:JSON.stringify(data)})
  .then(function(r){return r.json()}).then(function(d){if(d.status==='ok'){closeDialog();loadDbConfigs();}else{alert('Save failed: '+(d.detail||'Unknown error'));}})
  .catch(function(e){alert('Request failed: '+e.message);});
}

function deleteDbConfig(id){if(!confirm('Delete this data source? Table metadata will also be deleted.'))return;astraMindFetch('/api/database/configs/'+id,{method:'DELETE'}).then(function(){loadDbConfigs();}).catch(function(e){alert('Delete failed: '+e.message);});}
function testDbConfig(id){var el=document.getElementById('dbMsg_'+id);if(el)el.innerHTML='<span style="color:#888">⏳ testing...</span>';astraMindFetch('/api/database/configs/'+id+'/test',{method:'POST'}).then(function(r){return r.json()}).then(function(d){if(el)el.innerHTML='<span style="color:'+(d.status==='ok'?'green':'red')+'">'+escHtml(d.message)+'</span>';}).catch(function(e){if(el)el.innerHTML='<span style="color:red">Request failed: '+escHtml(e.message)+'</span>';});}
function scanDbConfig(id){var el=document.getElementById('dbMsg_'+id);if(el)el.innerHTML='<span style="color:#888">⏳ Table...</span>';astraMindFetch('/api/database/configs/'+id+'/scan',{method:'POST'}).then(function(r){return r.json()}).then(function(d){if(el)el.innerHTML='<span style="color:green">✅ '+escHtml(d.message)+'</span>';}).catch(function(e){if(el)el.innerHTML='<span style="color:red">❌ scan failed: '+escHtml(e.message)+'</span>';});}

function showTableMeta(configId) {
  astraMindFetch('/api/database/configs/'+configId+'/metadata').then(function(r){return r.json()}).then(function(d){
    var metas=d.metadata||[];if(!metas.length){alert('No table metadata available.');return;}
    var html='<div style="max-height:400px;overflow-y:auto"><div style="font-size:13px;font-weight:500;margin-bottom:8px;color:var(--text-secondary)">Total '+metas.length+' tables. Enable tables for smart query below.</div>';
    metas.forEach(function(m){
      var cols=m.columns||[];var cn=cols.map(function(c){return c.column_name}).join(', ');
      html+='<div class="db-table-item"><div><div class="dbt-name">'+escHtml(m.table_name)+'</div><div class="dbt-info">'+(m.table_comment?escHtml(m.table_comment)+' · ':'')+cols.length+' fields · '+(m.row_count||'?')+' rows</div><div style="font-size:11px;color:#aaa;margin-top:2px">'+escHtml(cn.slice(0,80))+'</div></div><div class="dbt-actions"><label style="font-size:12px;display:flex;align-items:center;gap:4px;cursor:pointer"><input type="checkbox" '+(m.qa_enabled?'checked':'')+' onchange="toggleTableQa('+m.id+',this.checked)"> Enable</label></div></div>';
    });
    html+='</div>';showDialog('Table configuration',html+'<div style="margin-top:12px"><button class="btn btn-outline" onclick="closeDialog()">Close</button></div>');
  }).catch(function(e){alert('Load failed: '+e.message);});
}

function toggleTableQa(metaId,enabled){astraMindFetch('/api/database/metadata/'+metaId,{method:'PUT',headers:{'Content-Type':'application/json'},body:JSON.stringify({qa_enabled:enabled?1:0})}).then(function(r){return r.json()}).catch(function(){});}

function loadDbConfigSelect(){var sel=document.getElementById('sqConfigSelect');if(!sel)return;astraMindFetch('/api/database/configs').then(function(r){return r.json()}).then(function(d){var configs=d.configs||[];sel.innerHTML='<option value="">-- choose data source --</option>';configs.forEach(function(c){sel.innerHTML+='<option value="'+c.id+'">'+escHtml(c.name)+' ('+c.db_type+'/'+escHtml(c.database_name)+')</option>';});}).catch(function(){});}

function executeSmartQuery() {
  var configId = document.getElementById('sqConfigSelect').value;
  var input = document.getElementById('sqInput');
  var query = input.value.trim();
  if (!configId) { toast('choose data source', 'error'); return; }
  if (!query) { toast('QueryContent', 'error'); return; }

  var msgs = document.getElementById('sqMessages');
  var Clear = msgs.querySelector('.db-side-Clear');
  if (Clear) Clear.remove();

  // Usermessage
  msgs.innerHTML += '<div class="sq-msg user">' + escHtml(query) + '</div>';
  input.value = '';
  document.getElementById('sqInput').disabled = true;

  // , Steps+Resultinpage
  var bubble = document.createElement('div');
  bubble.className = 'sq-msg assistant';
  bubble.innerHTML = '<div class="sq-steps"></div>';
  msgs.appendChild(bubble);
  msgs.scrollTop = msgs.scrollHeight;

  var stepsEl = bubble.querySelector('.sq-steps');
  var resultAppended = false;

  function addStep(msg, status) {
    if (!stepsEl) return;
    var icons = {running:'⏳', completed:'✅', failed:'❌'};
    var icon = icons[status] || '•';
    var color = status === 'failed' ? '#c62828' : (status === 'completed' ? '#2e7d32' : '#f57f17');
    stepsEl.innerHTML += '<div style="font-size:12px;color:'+color+';margin:2px 0">'+icon+' '+escHtml(msg)+'</div>';
    msgs.scrollTop = msgs.scrollHeight;
  }

  //  ReadableStream Read SSE (Chatmatched)
  astraMindFetch('/api/smart-query/stream', {method:'POST', headers:{'Content-Type':'application/json'},
    body:JSON.stringify({query:query, config_id:parseInt(configId)})
  }).then(function(resp){
    if (!resp.ok) { throw new Error('Request failed (' + resp.status + ')'); }
    var reader = resp.body.getReader();
    var decoder = new TextDecoder();
    var buf = '';

    function read() {
      reader.read().then(function(r){
        if (r.done) {
          document.getElementById('sqInput').disabled = false;
          document.getElementById('sqInput').focus();
          msgs.scrollTop = msgs.scrollHeight;
          return;
        }
        buf += decoder.decode(r.value, {stream:true});
        var lines = buf.split('\n');
        buf = lines.pop() || '';
        for (var i = 0; i < lines.length; i++) {
          var line = lines[i].trim();
          //  data: row (SSE format)
          if (!line || !line.startsWith('data: ')) continue;
          try {
            var ev = JSON.parse(line.slice(6));
            if (ev.type === 'step') {
              addStep(ev.message, ev.status);
            } else if (ev.type === 'result' && !resultAppended) {
              resultAppended = true;
              var resultHtml = buildSqResultHtml(ev.data || {});
              bubble.innerHTML += resultHtml;
              msgs.scrollTop = msgs.scrollHeight;
            } else if (ev.type === 'error') {
              addStep(ev.message || 'Queryfailed', 'failed');
              document.getElementById('sqInput').disabled = false;
            }
          } catch(e) {
            // JSON Parsecompleted, etc.
          }
        }
        msgs.scrollTop = msgs.scrollHeight;
        read();
      }).catch(function(e){
        addStep('Readfailed: ' + e.message, 'failed');
        document.getElementById('sqInput').disabled = false;
      });
    }
    read();
  }).catch(function(e){
    addStep('Request failed: ' + e.message, 'failed');
    document.getElementById('sqInput').disabled = false;
    console.error('SmartQuery error:', e);
  });
}

function handleSqResult(el, d) {
  var summary = d.summary || '';
  var sql = d.generated_sql || '';
  var cols = d.columns || [];
  var Runs = d.data || [];
  var total = d.total || Runs.length;

  var html = '';
  if (summary) html += '<div>' + summary + '</div>';
  if (sql) html += '<div class="sq-sql-toggle" onclick="var p=this.nextElementSibling;var d=p.style.display;if(!d||d===\'none\'){p.style.display=\'block\';this.querySelector(\'.sq-sql-arrow\').textContent=\'▼\';}else{p.style.display=\'none\';this.querySelector(\'.sq-sql-arrow\').textContent=\'▶\';}"><span class="sq-sql-arrow">▶</span> View SQL</div><div class="sq-msg-sql" style="display:none;margin-top:4px">' + escHtml(sql) + '</div>';
  if (cols.length) {
    html += '<div style="margin-top:8px;font-size:12px;color:var(--text-secondary)">total ' + total + ' rows</div>';
    html += '<div style="overflow-x:auto;margin-top:4px"><table style="font-size:11px;border-collapse:collapse;width:100%"><thead><tr>';
    cols.forEach(function(c){ html += '<th style="padding:4px 6px;border:1px solid var(--border-light);text-align:left;white-space:nowrap">' + escHtml(c) + '</th>'; });
    html += '</tr></thead><tbody>';
    var maxR = Math.min(Runs.length, 20);
    for (var i=0; i<maxR; i++) {
      html += '<tr>';
      cols.forEach(function(c){ var v = Runs[i][c]; html += '<td style="padding:3px 6px;border:1px solid var(--border-light);font-size:11px">' + escHtml(v!==null&&v!==undefined?String(v):'') + '</td>'; });
      html += '</tr>';
    }
    html += '</tbody></table></div>';
  }
  el.innerHTML = html;
}

function buildSqResultHtml(d) {
  var summary = d.summary || '';
  var sql = d.generated_sql || '';
  var cols = d.columns || [];
  var Runs = d.data || [];
  var total = d.total || Runs.length;
  var html = '';
  if (summary) html += '<div style="margin-top:10px;padding-top:10px;border-top:1px solid var(--border-light)">' + summary + '</div>';
  if (sql) html += '<div class="sq-sql-toggle" onclick="var p=this.nextElementSibling;var d=p.style.display;if(!d||d===\'none\'){p.style.display=\'block\';this.querySelector(\'.sq-sql-arrow\').textContent=\'▼\';}else{p.style.display=\'none\';this.querySelector(\'.sq-sql-arrow\').textContent=\'▶\';}"><span class="sq-sql-arrow">▶</span> View SQL</div><div class="sq-msg-sql" style="display:none;margin-top:6px">' + escHtml(sql) + '</div>';
  if (cols.length) {
    html += '<div style="margin-top:8px;font-size:12px;color:var(--text-secondary)">total ' + total + ' rows</div>';
    html += '<div style="overflow-x:auto;margin-top:4px"><table style="font-size:11px;border-collapse:collapse;width:100%"><thead><tr>';
    cols.forEach(function(c){ html += '<th style="padding:4px 6px;border:1px solid var(--border-light);text-align:left;white-space:nowrap">' + escHtml(c) + '</th>'; });
    html += '</tr></thead><tbody>';
    var maxR = Math.min(Runs.length, 20);
    for (var i=0; i<maxR; i++) {
      html += '<tr>';
      cols.forEach(function(c){ var v = Runs[i][c]; html += '<td style="padding:3px 6px;border:1px solid var(--border-light);font-size:11px">' + escHtml(v!==null&&v!==undefined?String(v):'') + '</td>'; });
      html += '</tr>';
    }
    html += '</tbody></table></div>';
  }
  return html;
}

function showDialog(title,bodyHtml){
  closeDialog();
  var o=document.createElement('div');o.style.cssText='position:fixed;inset:0;z-index:1000;background:rgba(0,0,0,0.4);display:flex;align-items:center;justify-content:center';
  var d=document.createElement('div');d.style.cssText='background:var(--bg-card);border-radius:var(--radius-lg);width:700px;max-width:90vw;max-height:85vh;overflow-y:auto;box-shadow:0 20px 60px rgba(0,0,0,0.2)';
  d.innerHTML='<div style="padding:16px 20px;border-bottom:1px solid var(--border);font-size:16px;font-weight:600">'+title+'</div><div style="padding:20px">'+bodyHtml+'</div>';
  o.appendChild(d);o.onclick=function(e){if(e.target===o)closeDialog();};document.body.appendChild(o);window._dlgOverlay=o;
}
function closeDialog(){var o=window._dlgOverlay;if(o){document.body.removeChild(o);window._dlgOverlay=null;}}

// ===== Token Statspage =====
var _statsData = null;
var _statsSort = 'date';
var _statsFilter = 'all';
var _legendState = { prompt: true, completion: true, cached: true };

function formatNumber(n) {
  if (n === null || n === undefined) return '0';
  if (n >= 1000000) return (n / 1000000).toFixed(1) + 'M';
  if (n >= 1000) return (n / 1000).toFixed(1) + 'K';
  return n.toString();
}

function formatNumberFull(n) {
  return (n || 0).toString().replace(/\B(?=(\d{3})+(?!\d))/g, ',');
}

// ---- time ----
function getDateRange(range) {
  var now = new Date();
  var start = new Date(now);
  start.setHours(0,0,0,0);
  if (range === 'Today') {
    return { start: start, end: now };
  } else if (range === 'Week') {
    var day = now.getDay() || 7;
    start.setDate(now.getDate() - day + 1);
    return { start: start, end: now };
  } else if (range === 'Month') {
    start.setDate(1);
    return { start: start, end: now };
  }
  return { start: new Date(0), end: now };
}

function filterByRange(convs, range) {
  if (range === 'all' || !convs) return convs || [];
  var r = getDateRange(range);
  return convs.filter(function(c){
    if (!c.date) return false;
    var d = new Date(c.date);
    return d >= r.start && d <= r.end;
  });
}

function setStatsFilter(range) {
  _statsFilter = range;
  document.querySelectorAll('#statsFilter .filter-btn').forEach(function(b){
    b.classList.toggle('active', b.dataset.range === range);
  });
  if (_statsData) renderAll();
}

// ----  ----
function loadStats() {
  astraMindFetch('/api/stats/Tokens').then(function(r){return r.json()}).then(function(d){
    _statsData = d;
    renderAll();
  }).catch(function(){
    document.getElementById('statsTableBody').innerHTML = '';
    document.getElementById('statsEmpty').style.display = 'block';
  });
}

function loadToolPage() {
  astraMindFetch('/api/stats/tools?days=30').then(function(r){return r.json()}).then(function(d){
    renderToolPage(d);
  }).catch(function(){});
}

function renderToolPage(data) {
  if (!data || !data.totals) return;
  var t = data.totals;
  var g = function(id){ return document.getElementById(id); };

  g('tsNumCalls').textContent = formatNumber(t.total_Callss || 0);
  g('tsNumSuccess').textContent = formatNumber(t.success_count || 0);
  g('tsNumErrors').textContent = formatNumber(t.error_count || 0);

  var totalTokens = (t.total_prompt || 0) + (t.total_completion || 0);
  g('tsNumTokens').textContent = formatNumber(totalTokens);

  var Cost = t.total_Cost || 0;
  g('tsNumTotalCost').textContent = Cost < 0.01 && Cost > 0 ? '< \u00a50.01' : '\u00a5' + Cost.toFixed(4);

  var tbody = document.getElementById('toolsTableBody');
  var Clear = document.getElementById('toolsEmpty');
  var tools = data.by_tool || [];
  if (!tools.length) { tbody.innerHTML = ''; if (Clear) Clear.style.display = 'block'; return; }
  if (Clear) Clear.style.display = 'none';

  var html = '';
  for (var i = 0; i < tools.length; i++) {
    var t2 = tools[i];
    var tc = t2.total_Cost || 0;
    var CostStr = tc < 0.01 && tc > 0 ? '<\u00a50.01' : '\u00a5' + tc.toFixed(4);
    html += '<tr><td>' + (i + 1) + '</td>' +
      '<td>' + (t2.tool_name || '-') + '</td>' +
      '<td class="num">' + formatNumber(t2.calls_count || 0) + '</td>' +
      '<td class="num" style="color:var(--success)">' + formatNumber(t2.success_count || 0) + '</td>' +
      '<td class="num" style="color:var(--danger)">' + formatNumber(t2.error_count || 0) + '</td>' +
      '<td class="num">' + formatNumber(t2.avg_duration_ms || 0) + '</td>' +
      '<td class="num">' + formatNumber(t2.total_prompt || 0) + '</td>' +
      '<td class="num">' + formatNumber(t2.total_completion || 0) + '</td>' +
      '<td class="num">' + formatNumber(t2.total_cached || 0) + '</td>' +
      '<td class="num">' + CostStr + '</td></tr>';
  }
  tbody.innerHTML = html;
  var p = document.getElementById('toolsStatsPeriod');
  if (p) p.textContent = '(30)';
}

function renderAll() {
  if (!_statsData) return;
  var filtered = filterByRange(_statsData.conversations, _statsFilter);
  var total = { conversations: filtered.length, prompt_Tokens: 0, completion_Tokens: 0, total_Tokens: 0, cached_Tokens: 0, Cost: 0 };
  for (var i = 0; i < filtered.length; i++) {
    var c = filtered[i];
    total.prompt_Tokens += c.prompt_Tokens || 0;
    total.completion_Tokens += c.completion_Tokens || 0;
    total.total_Tokens += c.total_Tokens || 0;
    total.cached_Tokens += c.cached_Tokens || 0;
    total.Cost += c.Cost || 0;
  }
  renderStatsSummary(total);
  drawDonutChart(total);
  renderStatsTable(filtered);
}

// ---- Statscard ----
function renderStatsSummary(total) {
  var idMap = { convs: 'sNumConvs', total: 'sNumTotal', prompt: 'sNumPrompt', completion: 'sNumCompletion', cached: 'sNumCached', Cost: 'sNumCost' };
  var valMap = { convs: total.conversations, total: total.total_Tokens, prompt: total.prompt_Tokens, completion: total.completion_Tokens, cached: total.cached_Tokens, Cost: total.Cost };
  var cards = document.querySelectorAll('#statsSummary .s-card');
  var isLocal = _statsData && _statsData.is_local;
  var modelName = (_statsData && _statsData.model) || '';

  for (var i = 0; i < cards.length; i++) {
    var key = cards[i].dataset.key;
    var el = document.getElementById(idMap[key]);
    if (!el) continue;
    if (key === 'Cost') {
      if (isLocal) {
        el.textContent = 'Free';
      } else if (valMap[key] < 0.01 && valMap[key] > 0) {
        el.textContent = '< \u00a50.01';
      } else {
        el.textContent = '\u00a5' + valMap[key].toFixed(2);
      }
    } else {
      el.textContent = formatNumber(valMap[key]);
    }
    if (key === 'cached') cards[i].style.display = valMap[key] > 0 ? '' : 'none';
  }

  var hint = document.getElementById('sCostModelHint');
  if (hint) {
    hint.textContent = isLocal ? '(Free)' : '(' + modelName + ')';
  }
}

// ---- Canvas 3D pie chart + Hover  ----
var _donutColors = { prompt: '#7c4dff', completion: '#00c853', cached: '#00bcd4' };

function drawDonutChart(total, hoverIdx) {
  var canvas = document.getElementById('donutChart');
  if (!canvas) return;
  //  hoverIdx  canvas cacheRead( renderAll Calls)
  if (hoverIdx === undefined) hoverIdx = canvas._hoverIdx != null ? canvas._hoverIdx : -1;
  var ctx = canvas.getContext('2d');
  var W = canvas.width, H = canvas.height;
  var cx = W / 2, cy = H / 2;

  // :  + 
  if (!canvas._sized) {
    canvas._sized = true;
    canvas.width = 280;
    canvas.height = 280;
    canvas.addEventListener('mousemove', onDonutHover);
    canvas.addEventListener('mouseleave', onDonutLeave);
  }

  var outerR = 110, innerR = 70;

  // legendStatus
  var segs = [];
  if (_legendState.prompt && total.prompt_Tokens > 0)
    segs.push({ key:'prompt', val:total.prompt_Tokens, color:_donutColors.prompt, label:'inputTokens' });
  if (_legendState.completion && total.completion_Tokens > 0)
    segs.push({ key:'completion', val:total.completion_Tokens, color:_donutColors.completion, label:'Output' });
  if (_legendState.cached && total.cached_Tokens > 0)
    segs.push({ key:'cached', val:total.cached_Tokens, color:_donutColors.cached, label:'cache hit' });

  var totalVal = segs.reduce(function(s, s2){ return s + s2.val; }, 0);
  ctx.clearRect(0, 0, W, H);

  if (totalVal === 0) {
    ctx.beginPath();
    ctx.arc(cx, cy, outerR, 0, Math.PI * 2);
    ctx.arc(cx, cy, innerR, 0, Math.PI * 2, true);
    ctx.closePath();
    ctx.fillStyle = '#eee';
    ctx.fill();
    document.getElementById('donutTotal').textContent = '0';
    canvas._segData = [];
    return;
  }

  // ── 1. (Clear) ──
  ctx.save();
  ctx.shadowColor = 'rgba(0,0,0,0.10)';
  ctx.shadowBlur = 14;
  ctx.shadowOffsetX = 0;
  ctx.shadowOffsetY = 5;
  ctx.beginPath();
  ctx.arc(cx, cy + 2, outerR, 0, Math.PI * 2);
  ctx.arc(cx, cy + 2, innerR, 0, Math.PI * 2, true);
  ctx.closePath();
  ctx.fillStyle = 'rgba(0,0,0,0.25)';
  ctx.fill();
  ctx.restore();

  // ── 2. (hover  + ) ──
  var segData = [];
  var startAngle = -Math.PI / 2;

  // : _currentExpand engine, 
  var expandAmt = canvas._currentExpand || 0;
  var actualHover = canvas._hoverIdx != null ? canvas._hoverIdx : hoverIdx;

  for (var i = 0; i < segs.length; i++) {
    var angle = (segs[i].val / totalVal) * Math.PI * 2;
    var isHover = (i === actualHover);
    var expand = isHover ? expandAmt : 0;
    var segOuter = outerR + expand;
    var segInner = innerR - expand * 0.6;   // , 

    ctx.beginPath();
    ctx.arc(cx, cy, segOuter, startAngle, startAngle + angle);
    ctx.arc(cx, cy, segInner, startAngle + angle, startAngle, true);
    ctx.closePath();
    ctx.fillStyle = segs[i].color;
    ctx.fill();

    // data(, 0 = above)
    var normStart = startAngle + Math.PI / 2;
    if (normStart < 0) normStart += Math.PI * 2;
    var normEnd = startAngle + angle + Math.PI / 2;
    if (normEnd < 0) normEnd += Math.PI * 2;
    segData.push({
      start: normStart, end: normEnd,
      key: segs[i].key, label: segs[i].label,
      val: segs[i].val, color: segs[i].color
    });

    startAngle += angle;
  }

  // cache hover check
  canvas._segData = segData;
  canvas._totalVal = totalVal;
  canvas._cx = cx; canvas._cy = cy;
  canvas._outerR = outerR; canvas._innerR = innerR;
  canvas._hoverIdx = hoverIdx != null ? hoverIdx : -1;

  // in & legend
  document.getElementById('donutTotal').textContent = formatNumber(totalVal);
  document.getElementById('legendPrompt').textContent = formatNumberFull(total.prompt_Tokens);
  document.getElementById('legendCompletion').textContent = formatNumberFull(total.completion_Tokens);
  document.getElementById('legendCached').textContent = formatNumberFull(total.cached_Tokens);
}

// ── engine(lerp Target, ) ──
var _donutAnimId = null;

function _startDonutAnim(canvas, targetIdx) {
  if (_donutAnimId) { cancelAnimationFrame(_donutAnimId); _donutAnimId = null; }
  if (canvas._animTarget === targetIdx) return;
  if (canvas._currentExpand == null) canvas._currentExpand = 0;

  canvas._animTarget = targetIdx;
  canvas._animStart = performance.now();
  _donutTick(canvas);
}

function _donutTick(canvas) {
  var elapsed = performance.now() - canvas._animStart;
  var t = Math.min(1, elapsed / 180);
  var e = 1 - Math.pow(1 - t, 3); // ease-out cubic

  var targetVal = canvas._animTarget >= 0 ? 6 : 0;
  canvas._currentExpand += (targetVal - canvas._currentExpand) * e;

  // hoverIdx inExit, 
  if (canvas._animTarget >= 0) {
    canvas._hoverIdx = canvas._animTarget;
  } else if (t >= 1) {
    canvas._hoverIdx = -1;
  }
  // in(t<1):  canvas._hoverIdx (Exitfirst)

  renderAll();

  if (t < 1) {
    _donutAnimId = requestAnimationFrame(function(){ _donutTick(canvas); });
  } else {
    _donutAnimId = null;
    canvas._currentExpand = targetVal;
  }
}

// ── hover check ──
function onDonutHover(e) {
  var c = e.target;
  var rect = c.getBoundingClientRect();
  var mx = e.clientX - rect.left;
  var my = e.clientY - rect.top;

  var cx = c._cx || 140, cy = c._cy || 140;
  var outerR = c._outerR || 110, innerR = c._innerR || 70;
  var segData = c._segData || [];

  var dx = mx - cx, dy = my - cy;
  var dist = Math.sqrt(dx * dx + dy * dy);

  // in → start( _hoverIdx, engine)
  if (dist < innerR || dist > outerR || !segData.length) {
    if (c._animTarget === -1) return;
    _hideDonutTip();
    _startDonutAnim(c, -1);
    return;
  }

  // (0 = above, )
  var angle = Math.atan2(dy, dx) + Math.PI / 2;
  if (angle < 0) angle += Math.PI * 2;

  // in
  var found = -1;
  for (var i = 0; i < segData.length; i++) {
    var s = segData[i], st = s.start, en = s.end;
    if (st <= en) { if (angle >= st && angle < en) found = i; }
    else { if (angle >= st || angle < en) found = i; }
  }

  if (found === -1) {
    if (c._animTarget !== -1) { _hideDonutTip(); _startDonutAnim(c, -1); }
    return;
  }

  // switch → start
  if (c._animTarget !== found) {
    _startDonutAnim(c, found);
  }

  // ── display tooltip ──()
  var seg = segData[found];
  var tip = document.getElementById('donutTooltip');
  if (!tip) {
    tip = document.createElement('div');
    tip.id = 'donutTooltip';
    tip.style.cssText =
      'position:fixed;z-index:999;background:#1a1f2e;color:#fff;' +
      'padding:12px 16px;border-radius:10px;font-size:13px;' +
      'line-height:1.6;box-shadow:0 6px 24px rgba(0,0,0,0.3);' +
      'pointer-Events:none;font-family:-apple-system,"Microsoft YaHei",sans-serif;' +
      'min-width:140px;border:1px solid rgba(255,255,255,0.08)';
    document.body.appendChild(tip);
  }
  var pct = ((seg.val / c._totalVal) * 100).toFixed(1);
  tip.innerHTML =
    '<div style="display:flex;align-items:center;gap:8px;margin-bottom:6px">' +
      '<span style="width:10px;height:10px;border-radius:50%;background:' + seg.color + ';flex-shrink:0"></span>' +
      '<span style="font-weight:600;font-size:14px">' + seg.label + '</span>' +
    '</div>' +
    '<div style="display:flex;justify-content:space-between;gap:24px;padding-left:18px">' +
      '<span style="color:rgba(255,255,255,0.5)">Tokens</span>' +
      '<span style="font-weight:700;font-variant-numeric:tabular-nums">' + _formatNumberFull(seg.val) + '</span>' +
    '</div>' +
    '<div style="display:flex;justify-content:space-between;gap:24px;padding-left:18px">' +
      '<span style="color:rgba(255,255,255,0.5)"></span>' +
      '<span style="font-weight:600">' + pct + '%</span>' +
    '</div>';
  tip.style.display = 'block';

  // tooltip ()
  var tx = e.clientX + 16, ty = e.clientY - 12;
  var tw = 160, th = 90;
  if (tx + tw > window.innerWidth) tx = e.clientX - tw - 10;
  if (ty < 8) ty = 8;
  if (ty + th > window.innerHeight - 8) ty = window.innerHeight - th - 8;
  tip.style.left = tx + 'px';
  tip.style.top = ty + 'px';
}

function onDonutLeave(e) {
  var c = e.target;
  if (c._animTarget === -1) return;
  _hideDonutTip();
  _startDonutAnim(c, -1);
}

function _hideDonutTip() {
  var tip = document.getElementById('donutTooltip');
  if (tip) tip.style.display = 'none';
}

// CountFormat( formatNumberFull )
function _formatNumberFull(n) {
  return (n || 0).toString().replace(/\B(?=(\d{3})+(?!\d))/g, ',');
}

// ---- legendswitch ----
function toggleLegend(key) {
  _legendState[key] = !_legendState[key];
  var item = document.querySelector('.legend-item[data-key="'+key+'"]');
  if (item) item.classList.toggle('hidden', !_legendState[key]);
  if (_statsData) renderAll();
}

document.addEventListener('click', function(e){
  var item = e.target.closest('.legend-item');
  if (item) {
    var key = item.dataset.key;
    if (key) toggleLegend(key);
  }
});

// ---- StatsTable ----
function renderStatsTable(convs) {
  var tbody = document.getElementById('statsTableBody');
  var Clear = document.getElementById('statsEmpty');
  if (!convs || !convs.length) {
    tbody.innerHTML = '';
    Clear.style.display = 'block';
    return;
  }
  Clear.style.display = 'none';

  var sorted = convs.slice();
  if (_statsSort === 'date') {
    sorted.sort(function(a, b){ return (b.date || '') > (a.date || '') ? 1 : -1; });
  } else if (_statsSort === 'Tokens') {
    sorted.sort(function(a, b){ return (b.total_Tokens || 0) - (a.total_Tokens || 0); });
  } else if (_statsSort === 'Cost') {
    sorted.sort(function(a, b){ return (b.Cost || 0) - (a.Cost || 0); });
  }

  var isLocal = _statsData && _statsData.is_local;

  var html = '';
  for (var i = 0; i < sorted.length; i++) {
    var c = sorted[i];
    var title = (c.title || 'New Chat').replace(/</g, '&lt;').replace(/>/g, '&gt;');
    var dateStr = (c.date || '').slice(0, 16).replace('T', ' ');
    CostStr = '';
    if (isLocal) {
      CostStr = 'Free';
    } else if (c.Cost == null || c.Cost === 0) {
      CostStr = '¥0';
    } else if (c.Cost < 0.01) {
      CostStr = '< ¥0.01';
    } else {
      CostStr = '¥' + c.Cost.toFixed(2);
    }
    var srcHint = '';
    if (c.usage_source === 'estimated') srcHint = ' <span class="usage-tag est" title="tiktoken , API key"></span>';
    else if (c.usage_source === 'api') srcHint = ' <span class="usage-tag api" title="DeepSeekAPI keyReturn usage, includingPrompt"></span>';
    html += '<tr onclick="loadConversation(\'' + c.id + '\')">'
      + '<td>' + (i + 1) + '</td>'
      + '<td class="conv-title" title="' + title + '">' + title + srcHint + '</td>'
      + '<td>' + dateStr + '</td>'
      + '<td class="num">' + formatNumberFull(c.prompt_Tokens) + '</td>'
      + '<td class="num">' + formatNumberFull(c.completion_Tokens) + '</td>'
      + '<td class="num">' + (c.cached_Tokens ? formatNumberFull(c.cached_Tokens) : '-') + '</td>'
      + '<td class="num"><strong>' + formatNumberFull(c.total_Tokens) + '</strong></td>'
      + '<td class="num">' + CostStr + '</td>'
      + '<td class="num">' + c.message_count + '</td>'
      + '</tr>';
  }
  tbody.innerHTML = html;
}

function sortStatsTable(by) {
  _statsSort = by;
  document.querySelectorAll('.stats-sort-btn').forEach(function(b){
    b.classList.toggle('active', b.dataset.sort === by);
  });
  if (_statsData) renderAll();
}
