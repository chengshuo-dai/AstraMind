initAuth().then(function() {
  if (!window.astraMindAuthReady) return;
  checkStatus();
  loadThinkingSetting();
  loadIconTheme();
  loadModelSettings();
  loadAgentMode();
  updateModeUI(agentMode);
// ModeIcon theme
(function(){
  var rb = document.getElementById('modeBtnReact');
  var pb = document.getElementById('modeBtnPlan');
  if(rb) rb.innerHTML = _dualIcon('⚡','fa-bolt') + ' ';
  if(pb) pb.innerHTML = _dualIcon('📋','fa-clock') + ' plan';
})();
  loadWorkConfig();
  setInterval(checkStatus, 15000);
});

// high
document.getElementById('chatInput').addEventListener('input', function() {
  this.style.height = 'auto';
  this.style.height = Math.min(this.scrollHeight, 150) + 'px';
});
document.getElementById('splitInput').addEventListener('input', function() {
  this.style.height = 'auto';
  this.style.height = Math.min(this.scrollHeight, 100) + 'px';
});


// ===== Plan-and-Execute Mode =====
async function loadAgentMode() {
  try {
    var res = await astraMindFetch('/chat/mode?session_id=' + sessionId);
    var data = await res.json();
    if (data.session_id) sessionId = data.session_id;
    agentMode = data.mode || 'react';
    updateModeUI(agentMode);
  } catch(e) {}
}
async function setAgentMode(mode) {
  document.querySelectorAll('.mode-btn').forEach(function(b){b.classList.remove('active')});
  var btn = document.querySelector('.mode-btn[data-mode="' + mode + '"]');
  if (btn) btn.classList.add('active');
  agentMode = mode;
  localStorage.setItem('astramind_agent_mode', mode);
  try {
    await astraMindFetch('/chat/mode', {
      method: 'POST', headers: {'Content-Type': 'application/json'},
      body: JSON.stringify({session_id: sessionId, mode: mode})
    });
  } catch(e) {}
}
function updateModeUI(mode) {
  document.querySelectorAll('.mode-btn').forEach(function(b) {
    b.classList.toggle('active', b.dataset.mode === mode);
  });
}
