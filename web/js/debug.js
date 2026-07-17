
function toggleDebug() {
  var d = document.getElementById('debugDrawer');
  var btn = document.getElementById('debugBtn');
  if (d.classList.contains('open')) {
    d.classList.remove('open');
    if (btn) btn.style.background = '';
    if (btn) btn.style.color = '';
    if (_debugLogTimer) { clearInterval(_debugLogTimer); _debugLogTimer = null; }
  } else {
    d.classList.add('open');
    if (btn) btn.style.background = 'var(--primary)';
    if (btn) btn.style.color = '#fff';
    refreshDebugPanel();
    _debugLogTimer = setInterval(function() {
      if (debugActiveTab === 'logs') refreshDebugLogs();
      updateDebugBar();
    }, 3000);
  }
}

function clearDebugEvents() {
  debugEvents = [];
  document.getElementById('ddBody').innerHTML = '<div class="dd-empty">Debug events cleared.</div>';
  updateDebugBar();
}

function switchDebugTab(tab) {
  debugActiveTab = tab;
  document.querySelectorAll('.dd-tab').forEach(function(t){ t.classList.remove('active'); });
  var el = document.querySelector('.dd-tab[data-dtab="'+tab+'"]');
  if (el) el.classList.add('active');
  refreshDebugPanel();
}

function refreshDebugPanel() {
  if (debugActiveTab === 'events') renderEventTimeline();
  else if (debugActiveTab === 'tools') renderToolDetails();
  else if (debugActiveTab === 'logs') refreshDebugLogs();
  else if (debugActiveTab === 'raw') renderRawJSON();
}

function updateDebugBar() {
  var toolCount = 0;
  for (var i = 0; i < debugEvents.length; i++) {
    if (debugEvents[i].phase === 'tool_Calls') toolCount++;
  }
  var lastTime = debugEvents.length ? new Date(debugEvents[debugEvents.length-1]._time).toLocaleTimeString() : '--';
  document.getElementById('ddBar').textContent =
    'Events: ' + debugEvents.length + ' | Tool calls: ' + toolCount + ' | Last: ' + lastTime;
}

var _phaseLabel = {
  knowledge:       [_dualIcon('📖','fa-book-open')+' Knowledge Base', 'dd-knowledge'],
  thinking:        [_dualIcon('🤔','fa-brain')+' Thinking', 'dd-thinking'],
  self_check:      [_dualIcon('🔄','fa-rotate')+' confirm', 'dd-thinking'],
  think_token:     [_dualIcon('💭','fa-comment-dots')+' token', 'dd-thinking'],
  think_done:      [_dualIcon('✅','fa-circle-check')+' completed', 'dd-thinking'],
  tool_Calls:      [_dualIcon('🔧','fa-wrench')+' Calling tool', 'dd-tool-calls'],
  tool_continue:   [_dualIcon('⏳','fa-hourglass-half')+' Continuing tool call', 'dd-tool-calls'],
  tool_result:     [_dualIcon('📤','fa-cloud-arrow-down')+' Tool result', 'dd-toolresult'],
  plan_exec_start: [_dualIcon('⚡','fa-bolt')+' Plan execution', 'dd-thinking'],
  plan_fallback:   [_dualIcon('🔄','fa-rotate')+' Execute', 'dd-thinking'],
  plan_step:       [_dualIcon('📋','fa-clock')+' Plan step', 'dd-tool-calls'],
  plan_correction: [_dualIcon('🔧','fa-wrench')+' Step correction', 'dd-tool-calls'],
  plan_eval:       [_dualIcon('🔍','fa-magnifying-glass')+' Step verification', 'dd-thinking'],
  plan_eval_done:  [_dualIcon('✅','fa-circle-check')+' Verification complete', 'dd-thinking'],
  plan_answering:  [_dualIcon('🤔','fa-brain')+' analysis', 'dd-answer'],
  answering:       [_dualIcon('🗣','fa-comment')+' answer', 'dd-answer'],
  answer:          [_dualIcon('💬','fa-comments')+' answer', 'dd-answer'],
  error:           [_dualIcon('❌','fa-circle-xmark')+' Error', 'dd-error'],
  done:            [_dualIcon('🏁','fa-flag')+' completed', 'dd-answer']
};

function renderEventTimeline() {
  var body = document.getElementById('ddBody');
  if (!debugEvents.length) { body.innerHTML = '<div class="dd-empty">Waiting for chat events...</div>'; updateDebugBar(); return; }

  // Compact adjacent events of the same type.
  var groups = [];
  var start = Math.max(0, debugEvents.length - 150);
  for (var i = start; i < debugEvents.length; i++) {
    var e = debugEvents[i];
    var last = groups[groups.length - 1];
    if (last && last.phase === e.phase && e.phase !== 'tool_result' && e.phase !== 'error') {
      last.count++;
      last._time = e._time; // time
    } else {
      groups.push({ phase: e.phase, _time: e._time, tools: e.tools, tool: e.tool, result: e.result, message: e.message, count: 1 });
    }
  }

  var html = '';
  for (var g = 0; g < groups.length; g++) {
    var e = groups[g];
    var lb = _phaseLabel[e.phase] || [_dualIcon('📎','fa-link')+' '+e.phase, ''];
    var d = new Date(e._time);
    var time = d.toLocaleTimeString() + '.' + String(d.getMilliseconds()).padStart(3,'0');
    var countLabel = e.count > 1 ? ' <span style="color:#e8b84b;font-weight:600">×' + e.count + '</span>' : '';

    html += '<div class="dd-entry '+lb[1]+'">';
    html += '<span class="dd-time">'+time+'</span> ';
    html += '<span class="dd-phase">'+lb[0]+'</span>' + countLabel;

    if (e.phase === 'tool_Calls' && e.tools) {
      html += ' <span style="color:#6bcf7f">'+escHtml(e.tools.join(', '))+'</span>';
    }
    if (e.phase === 'tool_result') {
      html += ' <span style="color:#6bcf7f">'+escHtml(e.tool||'')+'</span>';
      var snippet = (e.result||'').substring(0, 100);
      html += '<div class="dd-detail dd-result">'+escHtml(snippet)+(e.result&&e.result.length>100?' ...':'')+'</div>';
    }
    if (e.phase === 'error') {
      html += '<div class="dd-detail" style="color:#e74c3c">'+escHtml(e.message||'')+'</div>';
    }
    html += '</div>';
  }
  body.innerHTML = html || '<div class="dd-empty"></div>';
  // Keep the view pinned to the bottom when the user is already near the end.
  if (body.scrollTop + body.clientHeight >= body.scrollHeight - 60) {
    body.scrollTop = body.scrollHeight;
  }
  updateDebugBar();
}

function renderToolDetails() {
  var body = document.getElementById('ddBody');
  var pairs = [];
  var pending = null;
  for (var i = 0; i < debugEvents.length; i++) {
    if (debugEvents[i].phase === 'tool_Calls') {
      pending = { time: debugEvents[i]._time, tools: debugEvents[i].tools || [], result: null };
    }
    if (debugEvents[i].phase === 'tool_result' && pending) {
      pending.result = debugEvents[i];
      pairs.push(pending);
      pending = null;
    }
  }

  if (!pairs.length) { body.innerHTML = '<div class="dd-empty">No tool-call records.</div>'; return; }

  var html = '';
  for (var j = 0; j < pairs.length; j++) {
    var p = pairs[j];
    var time = new Date(p.time).toLocaleTimeString();
    html += '<div class="dd-entry dd-tool-calls">';
    html += '<span class="dd-time">'+time+'</span> ';
    html += '<span class="dd-phase">🔧 '+escHtml(p.tools.join(', '))+'</span>';
    if (p.result) {
      html += '<div class="dd-detail dd-result" style="max-height:none">';
      html += escHtml((p.result.result||'').substring(0, 800));
      html += '</div>';
    } else {
      html += '<div class="dd-detail" style="color:#e8b84b">Waiting for result...</div>';
    }
    html += '</div>';
  }
  body.innerHTML = html;
  body.scrollTop = body.scrollHeight;
  updateDebugBar();
}

function renderRawJSON() {
  var body = document.getElementById('ddBody');
  if (!debugEvents.length) { body.innerHTML = '<div class="dd-empty">No data.</div>'; return; }

  var recent = debugEvents.slice(-30);
  var html = '<pre style="font-size:10px;line-height:1.4;white-space:pre-wrap;word-break:break-all">';
  for (var i = 0; i < recent.length; i++) {
    var obj = {};
    for (var k in recent[i]) { if (k !== '_time') obj[k] = recent[i][k]; }
    try {
      html += escHtml(JSON.stringify(obj, null, 2)) + '\n';
    } catch(e) {
      html += escHtml(String(obj)) + '\n';
    }
  }
  html += '</pre>';
  body.innerHTML = html;
  body.scrollTop = body.scrollHeight;
}

function refreshDebugLogs() {
  var body = document.getElementById('ddBody');
  body.innerHTML = '<div style="text-align:center;padding:20px;color:#5a6080"><div class="spinner"></div>Loading logs...</div>';

  astraMindFetch('/api/debug/logs?limit=100').then(function(r){return r.json()}).then(function(d){
    var logs = d.logs||[];
    if (!logs.length) { body.innerHTML = '<div class="dd-empty">No logs.</div>'; return; }
    var html = '';
    var start = Math.max(0, logs.length - 80);
    for (var i = start; i < logs.length; i++) {
      var l = logs[i];
      html += '<div class="dd-log-entry">';
      html += '<span class="dd-log-lvl dd-log-'+l.level+'">['+l.level+']</span>';
      html += '<span style="color:#6a7090">'+escHtml(l.logger)+'</span> ';
      html += '<span>'+escHtml(l.message)+'</span>';
      html += '</div>';
    }
    body.innerHTML = html || '<div class="dd-empty">No logs.</div>';
    body.scrollTop = body.scrollHeight;
  }).catch(function(e){
    body.innerHTML = '<div class="dd-empty">Failed to load logs: '+e.message+'</div>';
  });
}

// Refresh while the panel is open.
setInterval(function() {
  if (!document.getElementById('debugDrawer').classList.contains('open')) return;
  if (debugActiveTab === 'events') renderEventTimeline();
  else if (debugActiveTab === 'tools') renderToolDetails();
  updateDebugBar();
}, 2000);


// ===== DatabaseAdmin & smart query =====
var _sqAbort = null;
