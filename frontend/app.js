// Line icons come from icons.js; keep working (without icons) if it did not load.
if (typeof window.nfIcon !== "function") window.nfIcon = function () { return ""; };

const _fy = document.getElementById("footerYear"); if (_fy) _fy.textContent = new Date().getFullYear();
let lastGeneratedProjectName = "";

// =====================
// DOM ELEMENTS
// =====================
document.addEventListener('DOMContentLoaded', () => {

  const generateBtn = document.getElementById('generateBtn');
  const outputPanel = document.getElementById('outputPanel');
  const projectNameInput = document.getElementById('projectName');
  const projectTypeSelect = document.getElementById('projectType');
  const descriptionTextarea = document.getElementById('description');
  const existingProjectsGroup = document.getElementById('existingProjectsGroup');
  const existingProjectsSelect = document.getElementById('existingProjects');
  const loadProjectBtn = document.getElementById('loadProjectBtn');
  // feature checkboxes
  const optDatabase = document.getElementById('optDatabase');
  const optAuth = document.getElementById('optAuth');
  const optAdmin = document.getElementById('optAdmin');
  const optContact = document.getElementById('optContact');
  const optUpload = document.getElementById('optUpload');
  const tabButtons = document.querySelectorAll('.tab-button');
  const tabContents = document.querySelectorAll('.tab-content');
  const downloadBtn = document.getElementById('downloadBtn');
  const themeToggle = document.getElementById('themeToggle');
  const deployBtn = document.getElementById('deployBtn');
  const pushGithubBtn = document.getElementById('pushGithubBtn');
  const agentBtn = document.getElementById('agentBtn');
  const agentModal = document.getElementById('agentModal');
  const agentCloseBtn = document.getElementById('agentCloseBtn');
  const agentSendBtn = document.getElementById('agentSendBtn');
  const agentInput = document.getElementById('agentInput');
  const agentMessages = document.getElementById('agentMessages');
  const agentImageInput = document.getElementById('agentImageInput');

  // API base: if running on VSCode Live Server (port 5500), point to the backend Flask server on 5000.
  const apiBaseUrl = (() => {
    const { hostname, port } = window.location;
    if ((hostname === '127.0.0.1' || hostname === 'localhost') && port === '5500') {
      return 'http://127.0.0.1:5000';
    }
    return window.location.origin;
  })();

  let isMutating = false;
  let lastStableCode = null;

  const getAgentHistoryKey = () => 'nova_modifying_agent_chat_history_' + (lastGeneratedProjectName || 'default');

  function loadAgentHistory() {
    try {
      const raw = localStorage.getItem(getAgentHistoryKey());
      if (!raw) return;
      const items = JSON.parse(raw);
      if (!Array.isArray(items)) return;
      items.forEach(item => {
        appendAgentMessage(item.text, item.type, item.imageData, false);
      });
    } catch (e) {
      console.warn('Failed to load Copilot history', e);
    }
  }

  function saveAgentHistory() {
    try {
      const messages = Array.from(agentMessages.querySelectorAll('.message')).map(msg => {
        const type = msg.classList.contains('agent') ? 'agent' : 'user';
        const text = msg.querySelector('div')?.textContent || '';
        const img = msg.querySelector('img');
        const imageData = img ? img.src : null;
        return { text, type, imageData };
      });
      localStorage.setItem(getAgentHistoryKey(), JSON.stringify(messages));
    } catch (e) {
      console.warn('Failed to save Copilot history', e);
    }
  }

  function clearAgentHistory() {
    localStorage.removeItem(getAgentHistoryKey());
  }

  function switchAgentHistory() {
    // Clear current messages
    agentMessages.innerHTML = '';
    // Load history for new project
    loadAgentHistory();
  }

  loadAgentHistory();

  
  // GitHub Modal elements
  const githubModal = document.getElementById('githubModal');
  const githubCloseBtn = document.getElementById('githubCloseBtn');
  const githubUsername = document.getElementById('githubUsername');
  const githubRepoName = document.getElementById('githubRepoName');
  const githubToken = document.getElementById('githubToken');
  const githubSubmitBtn = document.getElementById('githubSubmitBtn');
  const githubCancelBtn = document.getElementById('githubCancelBtn');
  const githubMessage = document.getElementById('githubMessage');
  
  const previewFrame = document.getElementById('preview-frame');
  let designInsightsPanel = null;

  // new UI elements
  const sidebarButtons = document.querySelectorAll('.sidebar-button');
  const panels = document.querySelectorAll('.panel');
  const botMessages = document.getElementById('botMessages');
  const botInput = document.getElementById('botInput');
  const botSendBtn = document.getElementById('botSendBtn');
  const botClearBtn = document.getElementById('botClearBtn');
  const botImageInput = document.getElementById('botImageInput');
  const botSuggestions = document.getElementById('botSuggestions');
  const uploadInput = document.getElementById('uploadInput');
  const uploadList = document.getElementById('uploadList');

  // =====================
  // BACKEND ENDPOINTS
  // =====================
  const GENERATOR_API = apiBaseUrl;
  // Render API key entered in the UI is kept in memory only (never in localStorage).
  // Kept for this browser tab only (sessionStorage), so a page reload doesn't lose it mid-deploy.
  let sessionRenderKey = (() => { try { return sessionStorage.getItem('nova_renderKey'); } catch (e) { return null; } })();

  // Adds the optional builder token (NOVAFORGE_API_TOKEN) to every builder API call.
  const nativeFetch = window.fetch.bind(window);
  window.fetch = async (input, init = {}) => {
    const url = typeof input === 'string' ? input : (input && input.url) || '';
    if (!url.startsWith(GENERATOR_API + '/api/')) return nativeFetch(input, init);
    const isPublic = /\/api\/(health|auth\/config)$/.test(url.split('?')[0]);
    if (window.nfAuth && !isPublic) await window.nfAuth.ready;   // wait for sign-in (if accounts are on)
    const withToken = async (force) => {
      const headers = new Headers(init.headers || {});
      const tok = sessionStorage.getItem('nova_api_token');
      if (tok) headers.set('X-API-Key', tok);
      const idToken = window.nfAuth ? await window.nfAuth.getToken(force) : null;
      if (idToken) headers.set('Authorization', 'Bearer ' + idToken);
      return nativeFetch(input, { ...init, headers });
    };
    let res = await withToken();
    if (res.status === 401 && window.nfAuth && window.nfAuth.enabled) {
      const b = await res.clone().json().catch(() => ({}));
      if (b.authRequired) {
        res = await withToken(true);              // refresh an expired token once
        // background loads stay quiet for visitors; an action (POST, PUT, DELETE) asks them to sign in
        const method = String(init.method || 'GET').toUpperCase();
        if (res.status === 401 && method !== 'GET') window.nfAuth.requireSignIn();
      }
    }
    if (res.status === 401) {
      const body = await res.clone().json().catch(() => ({}));
      if (String(body.error || '').includes('X-API-Key')) {
        const tok = prompt('This NovaForge server requires an access token (NOVAFORGE_API_TOKEN):');
        if (tok) {
          sessionStorage.setItem('nova_api_token', tok.trim());
          res = await withToken();
        }
      }
    }
    return res;
  };

  function escapeHtml(v) {
    return String(v ?? '').replace(/[&<>"']/g, c => ({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));
  }

  // Renders the validation report, metrics and functional checks (Validation tab).
  function updateGenerationInsights(code) {
    const el = document.getElementById('validation-report');
    if (!el) return;
    const v = code && code.validation;
    if (!v) {
      el.innerHTML = '<p class="muted">Validation results appear here after generation.</p>';
      return;
    }
    const m = v.metrics || {};
    const metric = (label, val) => `<div class="metric"><span class="metric-value">${val ?? '-'}${typeof val === 'number' ? '%' : ''}</span><span class="metric-label">${label}</span></div>`;
    const checks = (v.checks || []).map(c => `<li class="${c.passed ? 'ok' : (c.critical ? 'fail' : 'warn')}">${c.passed ? '✓' : (c.critical ? '✕' : '!')} ${escapeHtml(c.name)}${c.detail ? ` <small>(${escapeHtml(c.detail)})</small>` : ''}</li>`).join('');
    const f = code.functional || {};
    const rt = (f.runtime && f.runtime.checks) || {};
    const fchecks = Object.entries(rt).map(([k, c]) => `<li class="${c.ok ? 'ok' : 'fail'}">${c.ok ? '✓' : '✕'} ${escapeHtml(k.replace(/_/g, ' '))}</li>`).join('');
    const api = (code.apiContract || []).map(l => `<li><code>${escapeHtml(l)}</code></li>`).join('');
    el.innerHTML = `
      <div class="metric-row">
        ${metric('Validation score', m.validationScore)}
        ${metric('HTML completeness', m.htmlCompleteness)}
        ${metric('Section integrity', m.sectionIntegrity)}
        ${metric('Component completeness', m.componentCompleteness)}
      </div>
      <p><strong>Engine:</strong> ${escapeHtml(code.engine || 'n/a')}${code.model ? ' (' + escapeHtml(code.model) + ')' : ''}
         &middot; <strong>Refinement iterations:</strong> ${escapeHtml(code.iterations ?? '-')}
         &middot; <strong>Functional check:</strong> ${f.ok === undefined ? 'n/a' : (f.ok ? '✓ passed' : '✕ failed')}</p>
      ${code.warning ? `<p class="warn">${escapeHtml(code.warning)}</p>` : ''}
      <div class="report-columns">
        <div><h4>Validation checks</h4><ul class="check-list">${checks}</ul></div>
        <div><h4>Backend / deployment checks</h4><ul class="check-list">${fchecks || '<li>n/a</li>'}
          <li class="${f.structure && f.structure.ok ? 'ok' : 'fail'}">${f.structure && f.structure.ok ? '✓' : '✕'} project structure</li>
          <li class="${f.deploy_config && f.deploy_config.ok ? 'ok' : 'fail'}">${f.deploy_config && f.deploy_config.ok ? '✓' : '✕'} render.yaml / requirements</li></ul>
          ${api ? `<h4>Generated API</h4><ul class="api-list">${api}</ul>` : ''}</div>
      </div>`;
  }

  function withReport(code, data) {
    return Object.assign({}, code, {
      validation: data.validation ?? code.validation,
      functional: data.functional ?? code.functional,
      engine: data.engine ?? code.engine,
      model: data.model ?? code.model,
      iterations: data.iterations ?? code.iterations,
      apiContract: data.apiContract ?? code.apiContract,
      summary: data.summary ?? code.summary,
      siteType: data.siteType ?? code.siteType,
      archetype: data.archetype ?? code.archetype,
      warning: data.warning ?? null
    });
  }

  // 3-bullet architectural summary from the AI architect
  function renderArchSummary(code) {
    const el = document.getElementById('archSummary');
    if (!el) return;
    const bullets = (code && code.summary) || [];
    if (!bullets.length) { el.hidden = true; el.innerHTML = ''; return; }
    const tag = [code.siteType, code.archetype].filter(Boolean).map(escapeHtml).join(' · ');
    el.innerHTML = `<div class="arch-head"><strong>${nfIcon('cpu')} Architecture summary</strong>${tag ? `<span class="arch-tag">${tag}</span>` : ''}
      <span class="arch-engine">${escapeHtml(code.engine || '')}${code.model ? ' · ' + escapeHtml(code.model) : ''}</span></div>
      <ul>${bullets.map(b => `<li>${escapeHtml(b)}</li>`).join('')}</ul>`;
    el.hidden = false;
  }

  // AI / server status badge
  const aiStatusEl = document.getElementById('aiStatus');
  async function refreshAiStatus(runTest = false) {
    if (!aiStatusEl) return;
    try {
      if (runTest) {
        aiStatusEl.textContent = 'AI: testing...';
        const r = await fetch(`${GENERATOR_API}/api/test-ai`);
        const d = await r.json();
        aiStatusEl.textContent = d.ok ? `AI OK · ${d.model} · ${d.latencyMs} ms` : 'AI test failed';
        aiStatusEl.className = 'ai-status ' + (d.ok ? 'ok' : 'fail');
        aiStatusEl.title = d.ok ? '' : (d.error || '');
        return;
      }
      const r = await fetch(`${GENERATOR_API}/api/health`);
      const d = await r.json();
      const providerName = d.provider === 'openrouter' ? 'OpenRouter' : 'Gemini';
      aiStatusEl.textContent = d.aiConfigured ? `${providerName} ready` : 'No API key · templates';
      aiStatusEl.className = 'ai-status ' + (d.aiConfigured ? 'ok' : 'warn');
      aiStatusEl.title = `Storage: ${d.storage} | click to test the AI connection`;
    } catch (e) {
      aiStatusEl.textContent = 'Backend offline';
      aiStatusEl.className = 'ai-status fail';
      aiStatusEl.title = 'Start it with: python backend/app.py';
    }
  }
  if (aiStatusEl) aiStatusEl.addEventListener('click', () => refreshAiStatus(true));

  // Visitors can look around; building, editing, saving and publishing need an account.
  const NEEDS_ACCOUNT = {
    generateBtn: 'Sign in to generate your website. Your description stays on this page.',
    agentBtn: 'Sign in to edit your site with Copilot.',
    pushGithubBtn: 'Sign in to push your project to GitHub.',
    deployBtn: 'Sign in to deploy your site.',
    downloadBtn: 'Sign in to download your project.',
    loadProjectBtn: 'Sign in to open your saved projects.',
    uploadInput: 'Sign in to upload a project.',
  };
  document.addEventListener('click', (e) => {
    const a = window.nfAuth;
    if (!a || !a.enabled || a.user) return;
    const el = e.target.closest && e.target.closest(Object.keys(NEEDS_ACCOUNT).map(id => '#' + id).join(','));
    if (!el) return;
    e.preventDefault();
    e.stopImmediatePropagation();
    a.requireSignIn(NEEDS_ACCOUNT[el.id]);
  }, true);
  window.addEventListener('nf-signed-in', () => {
    refreshAiStatus();
    if (typeof refreshProjectList === 'function') refreshProjectList();
  });
  refreshAiStatus();

  // =====================
  // API KEY PANEL (Gemini or OpenRouter key pasted in the UI)
  // =====================
  const apiKeyModal = document.getElementById('apiKeyModal');
  const apiKeyInput = document.getElementById('apiKeyInput');
  const apiModelInput = document.getElementById('apiModelInput');
  const apiKeyMessage = document.getElementById('apiKeyMessage');
  const apiKeyCurrent = document.getElementById('apiKeyCurrent');
  const apiKeySaveBtn = document.getElementById('apiKeySaveBtn');

  function setKeyMessage(text, type = '') {
    if (!apiKeyMessage) return;
    apiKeyMessage.textContent = text;
    apiKeyMessage.className = 'form-message ' + type;
  }

  async function loadKeySettings() {
    try {
      const d = await (await fetch(`${GENERATOR_API}/api/settings/ai`)).json();
      if (!d.success) { apiKeyCurrent.textContent = 'Could not read the AI settings: ' + (d.error || 'unknown error'); return; }
      const remember = document.getElementById('apiRemember');
      if (remember && remember.parentElement) remember.parentElement.hidden = !!d.hosted;  // hosted: key lives in the host's environment
      const name = d.provider === 'openrouter' ? 'OpenRouter' : 'Google Gemini';
      apiKeyCurrent.innerHTML = d.configured
        ? `Active: <strong>${escapeHtml(name)}</strong> · model <code>${escapeHtml(d.model || '-')}</code> · key <code>${escapeHtml(d.maskedKey || '')}</code>`
        : 'No AI key configured. Generation uses the offline template engine until you add one.';
    } catch (e) {
      apiKeyCurrent.textContent = 'Backend offline: start it with python backend/app.py';
    }
  }

  function openApiKeyModal() {
    if (!apiKeyModal) return;
    apiKeyInput.value = '';
    setKeyMessage('');
    apiKeyModal.classList.remove('hidden');
    loadKeySettings();
    setTimeout(() => apiKeyInput.focus(), 50);
  }
  function closeApiKeyModal() { apiKeyModal && apiKeyModal.classList.add('hidden'); }

  document.getElementById('apiKeyBtn')?.addEventListener('click', openApiKeyModal);
  document.querySelectorAll('[data-open-api-key]').forEach(b => b.addEventListener('click', e => { e.preventDefault(); openApiKeyModal(); }));
  document.getElementById('apiKeyCloseBtn')?.addEventListener('click', closeApiKeyModal);
  document.getElementById('apiKeyCancelBtn')?.addEventListener('click', closeApiKeyModal);
  apiKeyModal?.addEventListener('click', e => { if (e.target === apiKeyModal) closeApiKeyModal(); });
  document.getElementById('apiKeyReveal')?.addEventListener('click', () => {
    apiKeyInput.type = apiKeyInput.type === 'password' ? 'text' : 'password';
  });
  apiKeyInput?.addEventListener('input', () => {
    const v = apiKeyInput.value.trim();
    const hint = v.startsWith('sk-or-') ? 'Looks like an OpenRouter key' : (v.startsWith('AIza') ? 'Looks like a Google Gemini key' : '');
    setKeyMessage(hint, 'info');
  });
  apiKeyInput?.addEventListener('keydown', e => { if (e.key === 'Enter') apiKeySaveBtn.click(); });

  apiKeySaveBtn?.addEventListener('click', async () => {
    const apiKey = apiKeyInput.value.trim();
    if (!apiKey) { setKeyMessage('Paste your API key first.', 'error'); return; }
    const provider = (document.querySelector('input[name="apiProvider"]:checked') || {}).value || 'auto';
    apiKeySaveBtn.disabled = true;
    setKeyMessage('Testing the key with a small request…', 'info');
    try {
      const res = await fetch(`${GENERATOR_API}/api/settings/ai`, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ apiKey, provider, model: apiModelInput.value.trim(), remember: document.getElementById('apiRemember').checked })
      });
      const d = await res.json();
      if (!d.success) throw new Error(d.error || `HTTP ${res.status}`);
      apiKeyInput.value = '';
      setKeyMessage(`Connected to ${d.provider === 'openrouter' ? 'OpenRouter' : 'Gemini'} (${d.model}, ${d.latencyMs} ms)${d.saved ? ' and saved.' : '.'}${d.note ? ' ' + d.note : ''}`, 'success');
      notify('AI key connected', 'success');
      loadKeySettings();
      refreshAiStatus();
      if (!d.note) setTimeout(closeApiKeyModal, 1200);
    } catch (err) {
      setKeyMessage(err.message, 'error');
    } finally {
      apiKeySaveBtn.disabled = false;
    }
  });

  document.getElementById('apiKeyClearBtn')?.addEventListener('click', async () => {
    if (!confirm('Remove the saved AI key from this computer?')) return;
    try {
      await fetch(`${GENERATOR_API}/api/settings/ai`, { method: 'DELETE' });
      setKeyMessage('Key removed.', 'success');
      loadKeySettings();
      refreshAiStatus();
    } catch (e) {
      setKeyMessage('Could not remove key: ' + e.message, 'error');
    }
  });

  // Escape closes any open modal
  document.addEventListener('keydown', e => {
    if (e.key !== 'Escape') return;
    document.querySelectorAll('.modal:not(.hidden)').forEach(m => m.classList.add('hidden'));
  });

  // Preview device sizes
  document.querySelectorAll('.device-btn').forEach(btn => btn.addEventListener('click', () => {
    document.querySelectorAll('.device-btn').forEach(b => b.classList.toggle('active', b === btn));
    const stage = document.querySelector('.preview-stage');
    if (stage) stage.dataset.device = btn.dataset.device;
  }));

  // Copy buttons on code tabs
  document.querySelectorAll('.copy-button').forEach(btn => btn.addEventListener('click', async () => {
    const target = document.getElementById(btn.dataset.target);
    if (!target || !target.textContent) return;
    try {
      await navigator.clipboard.writeText(target.textContent);
      const old = btn.textContent;
      btn.textContent = 'Copied ✓';
      setTimeout(() => { btn.textContent = old; }, 1200);
    } catch (e) {
      notify('Could not copy', 'error');
    }
  }));

  // Metrics panel (report chapter 7)
  async function refreshMetrics() {
    const el = document.getElementById('metricsContent');
    if (!el) return;
    el.textContent = 'Loading...';
    try {
      const d = await (await fetch(`${GENERATOR_API}/api/metrics`)).json();
      const pct = v => (v === null || v === undefined) ? '-' : v + '%';
      const engines = Object.entries(d.byEngine || {}).map(([k, b]) => `<tr><td>${escapeHtml(k)}</td><td>${b.generated}</td><td>${b.successful}</td><td>${pct(b.functionalAccuracy)}</td></tr>`).join('');
      el.innerHTML = `
        <div class="metric-row">
          <div class="metric"><span class="metric-value">${pct(d.functionalAccuracy)}</span><span class="metric-label">Functional accuracy (${d.generations} apps)</span></div>
          <div class="metric"><span class="metric-value">${pct(d.avgValidationScore)}</span><span class="metric-label">Avg validation score</span></div>
          <div class="metric"><span class="metric-value">${pct(d.avgSectionIntegrity)}</span><span class="metric-label">Avg section integrity</span></div>
          <div class="metric"><span class="metric-value">${pct(d.deployments && d.deployments.deploymentSuccessRate)}</span><span class="metric-label">Deployment success (${(d.deployments || {}).finished || 0} finished)</span></div>
        </div>
        <p>Average refinement iterations: ${d.avgIterations ?? '-'} &middot; Average generation time: ${d.avgDurationMs ? (d.avgDurationMs / 1000).toFixed(1) + ' s' : '-'}</p>
        <table class="metrics-table"><thead><tr><th>Engine</th><th>Generated</th><th>Successful</th><th>Accuracy</th></tr></thead><tbody>${engines || '<tr><td colspan="4">No generations yet</td></tr>'}</tbody></table>
        <p class="muted">Accuracy = successfully executed apps / generated apps &times; 100. An app counts as successful when its frontend is served, its backend API passes the smoke tests, its file structure is complete and its render.yaml is valid.</p>`;
    } catch (e) {
      el.textContent = 'Could not load metrics: ' + e.message;
    }
  }

  // =====================
  // THEME TOGGLE
  // =====================
  (function setupThemeToggle() {
    const prefersDark = window.matchMedia('(prefers-color-scheme: dark)').matches;
    let currentTheme = localStorage.getItem('theme') || (prefersDark ? 'dark' : 'light');
    document.documentElement.setAttribute('data-theme', currentTheme);

    if (themeToggle) {
      themeToggle.innerHTML = nfIcon(currentTheme === 'dark' ? 'sun' : 'moon');
      themeToggle.onclick = () => {
        currentTheme = currentTheme === 'dark' ? 'light' : 'dark';
        document.documentElement.setAttribute('data-theme', currentTheme);
        localStorage.setItem('theme', currentTheme);
        themeToggle.innerHTML = nfIcon(currentTheme === 'dark' ? 'sun' : 'moon');
      };
    }
  })();

  // =====================
  // TAB SWITCHING (code panels)
  // =====================
  function setActiveCodeTab(tabName) {
    document.querySelectorAll('.tab-button').forEach(b => b.classList.toggle('active', b.dataset.tab === tabName));
    document.querySelectorAll('.tab-content').forEach(c => c.classList.toggle('active', c.id === `${tabName}-tab`));
  }

  tabButtons.forEach(button => {
    button.addEventListener('click', () => {
      setActiveCodeTab(button.dataset.tab);
    });
  });

  // =====================
  // PANEL SWITCHING (sidebar)
  // =====================
  function showPanel(id) {
    panels.forEach(p => p.classList.toggle('hidden', p.id !== id));
    sidebarButtons.forEach(b => b.classList.toggle('active', b.dataset.panel === id));
    if (id === 'metrics-panel' && typeof refreshMetrics === 'function') refreshMetrics();
  }

  sidebarButtons.forEach(btn => {
    btn.addEventListener('click', () => {
      showPanel(btn.dataset.panel);
    });
  });
  // default
  showPanel('home-panel');

  // =====================
  // SIDEBAR COLLAPSE
  // =====================
  const sidebar = document.getElementById('sidebar');
  const sidebarToggle = document.getElementById('sidebarToggle');
  function setSidebarCollapsed(collapsed) {
    if (collapsed) {
      sidebar.classList.add('collapsed');
      sidebarToggle.innerHTML = nfIcon('chevronRight');
      localStorage.setItem('sidebarCollapsed', '1');
    } else {
      sidebar.classList.remove('collapsed');
      sidebarToggle.innerHTML = nfIcon('chevronLeft');
      localStorage.removeItem('sidebarCollapsed');
    }
  }
  if (sidebarToggle) {
    sidebarToggle.addEventListener('click', () => {
      setSidebarCollapsed(!sidebar.classList.contains('collapsed'));
    });
    // restore state
    setSidebarCollapsed(!!localStorage.getItem('sidebarCollapsed'));
  }

  // links that jump to panel
  document.body.addEventListener('click', e => {
    const link = e.target.closest('[data-panel-link]');
    if (link) {
      e.preventDefault();
      const target = link.getAttribute('data-panel-link');
      showPanel(target);
    }
  });

 // =====================
// STABLE PREVIEW ENGINE (FIXED)
// =====================
function updatePreview(html, css = "", js = "") {
  if (!previewFrame || !html) return;

  try {
    previewFrame.setAttribute(
      "sandbox",
      "allow-scripts allow-forms allow-modals"
    );

    const previewGuard = `
<script>
window.__IS_PREVIEW__ = true;
// The preview runs in an opaque-origin sandbox (no allow-same-origin), so it can
// never read NovaForge's own storage. Give generated code working in-memory
// storage and a mock of its backend API so it behaves like the real app.
(function () {
  function memStore() {
    var d = {};
    return {
      getItem: function (k) { return Object.prototype.hasOwnProperty.call(d, k) ? d[k] : null; },
      setItem: function (k, v) { d[k] = String(v); },
      removeItem: function (k) { delete d[k]; },
      clear: function () { d = {}; },
      key: function (i) { return Object.keys(d)[i] || null; },
      get length() { return Object.keys(d).length; }
    };
  }
  ['localStorage', 'sessionStorage'].forEach(function (name) {
    try { window[name].length; } catch (e) {
      try { Object.defineProperty(window, name, { value: memStore(), configurable: true }); } catch (e2) {}
    }
  });
  // starts empty, like a fresh server database: sites seed it with their own catalogue on first load
  var db = { items: [], nextId: 1, users: {}, messages: 0, orders: [] };
  function reply(body, status) {
    return Promise.resolve(new Response(JSON.stringify(body), { status: status || 200, headers: { 'Content-Type': 'application/json' } }));
  }
  var realFetch = window.fetch ? window.fetch.bind(window) : null;
  window.fetch = function (input, init) {
    var url = typeof input === 'string' ? input : (input && input.url) || '';
    var m = url.match(/^(?:https?:\\/\\/(?:localhost|127\\.0\\.0\\.1)(?::\\d+)?)?\\/api\\/([^?#]*)/);
    if (!m) return realFetch ? realFetch(input, init) : Promise.reject(new Error('fetch unavailable'));
    var path = m[1].replace(/\\/$/, ''), method = ((init && init.method) || 'GET').toUpperCase(), body = {};
    try { body = init && init.body && typeof init.body === 'string' ? JSON.parse(init.body) : {}; } catch (e) {}
    var idm = path.match(/^items\\/(\\d+)$/);
    if (path === 'health') return reply({ status: 'ok', preview: true });
    if (path === 'items' && method === 'GET') return reply(db.items);
    if (path === 'items' && method === 'POST') {
      if (!body.title && !body.name) return reply({ error: 'title is required' }, 400);
      var it = Object.assign({ description: '', category: '', price: 0, status: 'active' }, body, { id: db.nextId++, title: body.title || body.name, created_at: new Date().toISOString() });
      db.items.unshift(it); return reply(it, 201);
    }
    if (idm) {
      var id = +idm[1], idx = db.items.findIndex(function (x) { return x.id === id; });
      if (idx < 0) return reply({ error: 'Item not found' }, 404);
      if (method === 'DELETE') { db.items.splice(idx, 1); return reply({ success: true }); }
      if (method === 'PUT' || method === 'PATCH') { Object.assign(db.items[idx], body, { id: id }); return reply(db.items[idx]); }
      return reply(db.items[idx]);
    }
    if (path === 'auth/signup' || path === 'auth/login') {
      var email = String(body.email || '').toLowerCase();
      if (!email) return reply({ error: 'email required' }, 400);
      db.users[email] = db.users[email] || { id: Object.keys(db.users).length + 1, name: body.name || email.split('@')[0], email: email, role: 'user' };
      return reply({ token: 'preview-token', user: db.users[email] }, path === 'auth/signup' ? 201 : 200);
    }
    if (path === 'auth/me') { var u = Object.values(db.users)[0]; return u ? reply({ user: u }) : reply({ error: 'Not authenticated' }, 401); }
    if (path === 'auth/logout') return reply({ success: true });
    if (path === 'contact') { db.messages++; return reply({ success: true, message: 'Thanks! (preview)' }, 201); }
    if (path === 'orders' && method === 'GET') return reply(db.orders);
    if (path === 'orders' && method === 'POST') {
      if (!body.name || !body.email) return reply({ error: 'name and email are required' }, 400);
      var items = Array.isArray(body.items) ? body.items : [];
      var total = items.length ? items.reduce(function (t, i) { return t + (+i.price || 0) * (+i.qty || 1); }, 0) : (+body.total || 0);
      var kind = body.kind || 'order';
      var order = Object.assign({}, body, { id: db.orders.length + 1, kind: kind, total: total, status: 'new', created_at: new Date().toISOString() });
      db.orders.unshift(order);
      var label = { order: 'Order placed', reservation: 'Table reserved', booking: 'Booking confirmed', quote: 'Quote requested', signup: 'You are in' }[kind] || 'Received';
      return reply({ success: true, message: label + ' (#' + order.id + ', preview)', order: order }, 201);
    }
    if (path === 'upload') return reply({ success: true, filename: 'preview-file', url: '#' }, 201);
    if (path === 'admin/stats') return reply({ items: db.items.length, users: Object.keys(db.users).length, messages: db.messages, orders: db.orders.length });
    return reply({ error: 'Not available in preview' }, 404);
  };
})();

// helper to detect absolute/external URLs
const urlPattern = /^(https?:\\/\\/)?([\\w.-]+)\\.([a-z]{2,})/i;
function isExternalUrl(url) {
  if (!url) return false;
  const trimmed = url.trim();
  return urlPattern.test(trimmed);
}

// Keep every click inside the preview. The preview is an srcdoc iframe, so its base URL is the
// NovaForge page: a plain "#section" link would navigate the frame to NovaForge itself. In-page
// anchors are scrolled manually instead, and links to other pages are blocked with a short notice.
try {
  var __nfSIV = Element.prototype.scrollIntoView;
  Element.prototype.scrollIntoView = function (arg) {
    try {
      // inside a scrollable box (carousel, cart list, chat)? keep the native behaviour
      for (var p = this.parentElement; p && p !== document.body && p !== document.documentElement; p = p.parentElement) {
        var cs = getComputedStyle(p);
        if (/(auto|scroll)/.test(cs.overflowY + cs.overflowX) && (p.scrollHeight > p.clientHeight || p.scrollWidth > p.clientWidth)) {
          return __nfSIV.apply(this, arguments);
        }
      }
      var top = this.getBoundingClientRect().top + window.pageYOffset;
      var header = document.querySelector('header');
      var off = header && /fixed|sticky/.test(getComputedStyle(header).position) ? header.offsetHeight : 0;
      var smooth = arg && typeof arg === 'object' && arg.behavior === 'smooth';
      window.scrollTo({ top: Math.max(0, top - off), behavior: smooth ? 'smooth' : 'auto' });
    } catch (e) { return __nfSIV.apply(this, arguments); }
  };
} catch (e) {}
try {
  // focusing a field must not scroll the NovaForge page around the preview
  var __nfFocus = HTMLElement.prototype.focus;
  HTMLElement.prototype.focus = function (opts) {
    var o = Object.assign({}, opts || {}, { preventScroll: true });
    var r = __nfFocus.call(this, o);
    if (!(opts && opts.preventScroll)) {
      var rect = this.getBoundingClientRect();
      if (rect.top < 0 || rect.bottom > window.innerHeight) {
        window.scrollTo({ top: Math.max(0, rect.top + window.pageYOffset - window.innerHeight / 3) });
      }
    }
    return r;
  };
} catch (e) {}
function __nfNotice(msg) {
  try {
    var n = document.getElementById('__nf_notice');
    if (!n) {
      n = document.createElement('div'); n.id = '__nf_notice';
      n.style.cssText = 'position:fixed;left:50%;bottom:18px;transform:translateX(-50%);z-index:2147483647;background:#111;color:#fff;padding:10px 16px;border-radius:10px;font:14px/1.4 system-ui,sans-serif;box-shadow:0 6px 24px rgba(0,0,0,.3);max-width:90vw;transition:opacity .3s';
      document.body.appendChild(n);
    }
    n.textContent = msg; n.style.opacity = '1';
    clearTimeout(n.__t); n.__t = setTimeout(function () { n.style.opacity = '0'; }, 2600);
  } catch (e) {}
}
function __nfScrollTo(hash) {
  var id = decodeURIComponent((hash || '').replace(/^#/, ''));
  if (!id || id === 'top' || id === 'home' || id === 'hero') {
    var first = id ? document.getElementById(id) : null;
    window.scrollTo({ top: first ? first.getBoundingClientRect().top + window.pageYOffset : 0, behavior: 'smooth' });
    return;
  }
  var el = document.getElementById(id) || document.querySelector('[name="' + id.replace(/"/g, '') + '"]');
  if (!el) return;
  // scroll only this document (scrollIntoView would also scroll the NovaForge page around the preview)
  var header = document.querySelector('header');
  var offset = header && /fixed|sticky/.test(getComputedStyle(header).position) ? header.offsetHeight : 0;
  window.scrollTo({ top: el.getBoundingClientRect().top + window.pageYOffset - offset, behavior: 'smooth' });
}
document.addEventListener('click', function (e) {
  var link = e.target && e.target.closest ? e.target.closest('a[href]') : null;
  if (!link) return;
  var href = (link.getAttribute('href') || '').trim();
  if (!href || href.indexOf('javascript:') === 0) return;
  if (/^(mailto:|tel:|sms:)/i.test(href)) { e.preventDefault(); __nfNotice('Opens ' + href.split(':')[0] + ' on the live site: ' + href.replace(/^[a-z]+:/i, '')); return; }
  e.preventDefault();  // never let the srcdoc frame navigate (it would load NovaForge itself)
  if (href.charAt(0) === '#') {
    // the site's own handler (if any) still runs; we just make sure the scroll happens inside the preview
    setTimeout(function () { __nfScrollTo(href); }, 0);
    return;
  }
  var hashOnly = href.match(/^(?:\\.?\\/)?(?:index\\.html)?(#.*)$/i);
  if (hashOnly) { setTimeout(function () { __nfScrollTo(hashOnly[1]); }, 0); return; }
  if (href === '/' || /^(?:\\.\\/)?index\\.html$/i.test(href)) { window.scrollTo({ top: 0, behavior: 'smooth' }); return; }
  __nfNotice('External link (opens on the live site): ' + href);
}, true);

// block all form submissions
document.addEventListener('submit', e => {
  // let the page's own JS handle the form; just stop the browser from navigating away
  e.preventDefault();
}, true);

// block window.open and location navigation entirely
window.open = function(url) {
  console.warn('Blocked preview window.open to', url);
  return null;
};

const _assign = window.location.assign.bind(window.location);
const _replace = window.location.replace.bind(window.location);
window.location.assign = function(url) {
  console.warn('Blocked preview location.assign to', url);
};
window.location.replace = function(url) {
  console.warn('Blocked preview location.replace to', url);
};

</script>
`;

    const lower = html.trim().toLowerCase();
    const isFull =
      lower.startsWith("<!doctype") || lower.startsWith("<html");

    let finalDoc = html;

    if (isFull) {

      // Inject inside <head> safely (case insensitive)
      const headMatch = html.match(/<head[^>]*>/i);

      if (headMatch) {
        finalDoc = html.replace(
          headMatch[0],
          headMatch[0] + previewGuard
        );
      } else {
        // Inject before closing html
        finalDoc = html.replace(
          /<\/html>/i,
          previewGuard + "</html>"
        );
      }

      if (css) {
        finalDoc = finalDoc.replace(/<link[^>]+href="styles\/main\.css"[^>]*>/i, () => `<style>${css}</style>`);
        finalDoc = finalDoc.replace(/<link[^>]+href="style\.css"[^>]*>/i, () => `<style>${css}</style>`);
      }
      if (js) {
        finalDoc = finalDoc.replace(/<script[^>]+src="app\.js"[^>]*><\/script>/i, () => `<script>${js}</script>`);
      }

    } else {
      finalDoc = `
<!DOCTYPE html>
<html>
<head>
<meta charset="UTF-8">
<meta name="viewport" content="width=device-width, initial-scale=1.0">
<style>${css || ""}</style>
${previewGuard}
</head>
<body>
${html}
<script>${js || ""}</script>
</body>
</html>
`;
    }

    function sanitizePreviewHtml(htmlString) {
      try {
        const parser = new DOMParser();
        const doc = parser.parseFromString(htmlString, "text/html");
        const doctypeMatch = htmlString.match(/<!doctype[^>]*>/i);
        const doctype = doctypeMatch ? doctypeMatch[0] : "<!DOCTYPE html>";

        // disable navigation links to external sites (allow relative/internal routing)
        const urlPattern = /^(https?:\/\/)?([\w.-]+)\.([a-z]{2,})/i;
        function isExternalHref(url) {
          if (!url) return false;
          const trimmed = url.trim();
          return urlPattern.test(trimmed);
        }

        doc.querySelectorAll("a[href]").forEach(a => {
          const href = a.getAttribute("href") || "";
          if (!href || href.startsWith("#") || href.startsWith("javascript:")) return;
          if (!isExternalHref(href)) return; // keep relative / internal links working
          a.setAttribute("data-preview-href", href);
          a.setAttribute("href", "#");
          a.setAttribute("onclick", "return false");
        });

        // disable form submissions that would navigate to external URLs
        doc.querySelectorAll("form").forEach(f => {
          const action = f.getAttribute("action");
          if (action && isExternalHref(action)) {
            f.setAttribute("data-preview-action", action);
            f.setAttribute("action", "#");
            f.setAttribute("onsubmit", "return false");
          }
        });

        return `${doctype}\n${doc.documentElement.outerHTML}`;
      } catch (e) {
        console.warn("Preview sanitization failed", e);
        return htmlString;
      }
    }

    window.__nfPreviewDoc = sanitizePreviewHtml(finalDoc);
    previewFrame.srcdoc = window.__nfPreviewDoc;

  } catch (err) {
    console.error("Preview engine crashed:", err);
  }
}

  // =====================
  // UI LOCK
  // =====================

  // =====================
  // FEATURE CONSTRAINTS
  // =====================
  function updateFeatureConstraints() {
    // Every site type now gets a backend (orders, bookings, contact), so all features stay available.
    [optDatabase, optAuth, optAdmin, optContact, optUpload].forEach(cb => { if (cb) cb.disabled = false; });
  }

  // run once to set initial state
  updateFeatureConstraints();


  function lockUI(lock, mode = "generate") {
    isMutating = lock;
    generateBtn.disabled = lock;
    agentBtn.disabled = lock;

    if (mode === "feature") {
      agentBtn.innerHTML = nfIcon("bot") + (lock ? " Updating…" : " Copilot");
    } else {
      generateBtn.textContent = lock ? "Initializing…" : "Generate Website";
      if (outputPanel) outputPanel.classList.toggle('is-loading', lock);
      const empty = document.getElementById('outputEmpty');
      if (empty && lock) { empty.querySelector('h4').textContent = 'Building your project…'; empty.querySelector('p').textContent = 'Initializing the build…'; renderBuildSteps(0); }
      if (empty && !lock) {
        empty.querySelector('h4').textContent = 'Your project will appear here';
        empty.querySelector('p').innerHTML = 'Fill in the brief and click <strong>Generate Website</strong>.';
        const ol = document.getElementById('buildSteps'); if (ol) ol.hidden = true;
      }
    }
  }

  // =====================
  // RESPONSE NORMALIZER
  // =====================
  function normalizeCodeResponse(newCode) {
    if (!lastStableCode) return newCode;
    return {
      html: newCode.html ?? lastStableCode.html,
      css: newCode.css ?? lastStableCode.css,
      js: newCode.js ?? lastStableCode.js,
      backend: newCode.backend ?? lastStableCode.backend,
      blueprint: newCode.blueprint ?? lastStableCode.blueprint,
      analysis: newCode.analysis ?? lastStableCode.analysis,
      uiPlan: newCode.uiPlan ?? lastStableCode.uiPlan,
      projectStructure: newCode.projectStructure ?? lastStableCode.projectStructure,
      files: newCode.files ?? lastStableCode.files,
      validation: newCode.validation ?? lastStableCode.validation,
      functional: lastStableCode.functional,
      engine: lastStableCode.engine,
      model: lastStableCode.model,
      iterations: lastStableCode.iterations,
      apiContract: lastStableCode.apiContract
    };
  }

  // =====================
  // GENERATE PROJECT
  // =====================
  async function generateProject() {
    const projectName = projectNameInput.value || 'My Website';
    const projectType = projectTypeSelect.value;
    const description = descriptionTextarea.value;
    // collect features
    const features = [];
    const mode = (document.getElementById('genMode') || {}).value || 'ai';
    const backendFramework = (document.getElementById('backendFramework') || {}).value || 'Flask';
    [optDatabase, optAuth, optAdmin, optContact, optUpload].forEach(cb => {
      if (cb && cb.checked) features.push(cb.value);
    });

    if (!description.trim()) {
      alert("Please describe your project!");
      return;
    }

    lockUI(true, "generate");
    setAiBanner(null);
    try {
      // Builds run as server-side jobs: a page reload (e.g. Live Server auto-reload) can't lose them.
      const res = await fetch(`${GENERATOR_API}/api/generate/start`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ projectName, projectType, description, features, backendFramework, mode })
      });
      const start = await res.json();
      if (!start.success) throw new Error(start.error || `HTTP ${res.status}`);
      sessionStorage.setItem('nova_activeJob', JSON.stringify({ id: start.jobId, name: projectName, at: Date.now() }));
      await followJob(start.jobId);
    } catch (err) {
      console.error(err);
      notify("Generation failed: " + err.message, "error");
      lockUI(false, "generate");
    }
  }

  // Live build progress: the server's pipeline log is mapped to friendly steps.
  const BUILD_STEPS = [
    { title: 'Initializing the build', short: 'Initializing' },
    { title: 'Understanding your request', short: 'Analysing' },
    { title: 'Planning pages, design and content', short: 'Planning' },
    { title: 'Writing the website with AI', short: 'Writing code' },
    { title: 'Self-review and polish', short: 'Reviewing' },
    { title: 'Quality checks and fixes', short: 'Checking quality' },
    { title: 'Adding the database and API', short: 'Adding database' },
    { title: 'Saving project files', short: 'Saving files' },
    { title: 'Testing the API and pages', short: 'Testing' },
  ];
  function buildProgress(log) {
    let current = 0, detail = 'Starting the build server…';
    for (const line of log) {
      const l = String(line);
      if (/^Requirements:/.test(l)) {
        current = Math.max(current, 2);
        const f = (l.match(/features=\[(.*)\]/) || [])[1];
        detail = 'Request understood' + (f ? ' · features: ' + f.replace(/'/g, '') : '');
      } else if (/^AI content plan|^AI planning unavailable/.test(l)) {
        current = Math.max(current, 2); detail = /received/.test(l) ? 'AI plan received' : 'Using the built-in content plan';
      } else if (/^Plan:/.test(l)) {
        current = Math.max(current, 3);
        const niche = (l.match(/niche=([^,]+)/) || [])[1], vibe = (l.match(/vibe=([^,]+)/) || [])[1];
        detail = `Plan ready${niche ? ' · ' + niche : ''}${vibe ? ' · ' + vibe.replace(/-/g, ' ') + ' style' : ''}. The AI is writing the pages…`;
      } else if (/ wrote \d+ bytes/.test(l)) {
        current = Math.max(current, 4);
        const sc = (l.match(/checks ([\d.]+)%/) || [])[1];
        detail = `First version written${sc ? ' · quality score ' + sc + '%' : ''}. Reviewing it…`;
      } else if (/^Self-review|^Skipping self-review/.test(l)) {
        current = Math.max(current, 5); detail = /applied/.test(l) ? 'Review applied improvements' : 'Review done';
      } else if (/^Refining|^Iteration|^Stopping refinement/.test(l)) {
        current = Math.max(current, 5); detail = 'Fixing what the automatic checks found…';
      } else if (/^Built with the offline studio/.test(l)) {
        current = Math.max(current, 5); detail = 'Built with the offline studio engine' + (/unavailable/.test(l) ? ' (AI unavailable)' : '');
      } else if (/^Rule-based fixes|^AI output still failing/.test(l)) {
        current = Math.max(current, 5); detail = 'Applying final fixes (images, mobile layout, safety)';
      } else if (/^AI unavailable/.test(l)) {
        detail = 'The AI did not answer; switching to the backup engine';
      } else if (/^Adding the database/.test(l)) {
        current = Math.max(current, 6); detail = l.replace('Adding the database and API: ', 'Database + API: ');
      } else if (/^Saving project files/.test(l)) {
        current = Math.max(current, 7); detail = 'Writing index.html, style.css, app.js, server.py…';
      } else if (/^Running functional tests/.test(l)) {
        current = Math.max(current, 8); detail = 'Starting the generated server and testing its API…';
      } else if (/^Functional check/.test(l)) {
        current = 8; detail = /passed/.test(l) ? 'All tests passed. Opening the preview…' : 'Some tests failed; opening the preview…';
      }
    }
    if (!log.length) current = 1, detail = 'Reading your description and features…';
    return { current, detail };
  }
  function renderBuildSteps(current) {
    const ol = document.getElementById('buildSteps');
    if (!ol) return;
    ol.hidden = current < 0;
    ol.innerHTML = BUILD_STEPS.map((s, i) =>
      `<li class="${i < current ? 'done' : i === current ? 'active' : ''}"><span class="dot">${i < current ? '✓' : ''}</span>${escapeHtml(s.title)}</li>`).join('');
  }

  // Poll a generation job until it finishes; shows live progress from the pipeline log.
  async function followJob(jobId) {
    lockUI(true, "generate");
    const status = document.getElementById('outputEmpty');
    let failures = 0;
    try {
      while (true) {
        let data;
        try {
          const r = await fetch(`${GENERATOR_API}/api/generate/jobs/${jobId}`);
          data = await r.json();
          failures = 0;
        } catch (e) {
          if (++failures > 20) throw new Error('Lost contact with the NovaForge server.');
          await new Promise(r => setTimeout(r, 3000));
          continue;
        }
        if (data.status === 'missing') throw new Error(data.error);
        const mins = Math.floor((data.elapsed || 0) / 60), secs = (data.elapsed || 0) % 60;
        const clock = `${mins}:${String(secs).padStart(2, '0')}`;
        const prog = buildProgress(data.log || []);
        if (status) {
          const h = status.querySelector('h4'), p = status.querySelector('p');
          if (h) h.textContent = `Building your project… ${clock}`;
          if (p) p.textContent = prog.detail;
          renderBuildSteps(prog.current);
        }
        generateBtn.textContent = `${BUILD_STEPS[prog.current].short}…  ${clock}`;
        if (data.status === 'done') { showGenerationResult(data.result); break; }
        if (data.status === 'error') {
          if (data.aiStatus) setAiBanner(Object.assign({ ok: false }, data.aiStatus));
          throw new Error(data.error || 'Generation failed');
        }
        await new Promise(r => setTimeout(r, 2500));
      }
    } catch (err) {
      console.error(err);
      notify("Generation failed: " + err.message, "error");
    } finally {
      sessionStorage.removeItem('nova_activeJob');
      lockUI(false, "generate");
    }
  }

  // Clear statement of who built the site; AI failures (rate limit, quota, key, timeout) are never silent.
  function setAiBanner(st) {
    const el = document.getElementById('aiBanner');
    if (!el) return;
    if (!st) { el.hidden = true; el.innerHTML = ''; return; }
    el.className = 'ai-banner ' + (st.ok ? 'ok' : (st.kind === 'restored' ? 'info' : 'bad'));
    el.innerHTML = `<strong>${nfIcon(st.ok ? 'checkCircle' : (st.kind === 'restored' ? 'info' : 'alert'))} ${escapeHtml(st.title || '')}</strong>
      <span>${escapeHtml(st.message || '')}${st.fallback ? ' <b>' + escapeHtml(st.fallback) + '</b>' : ''}</span>
      ${st.raw ? `<details><summary>Provider error</summary><code>${escapeHtml(st.raw)}</code></details>` : ''}`;
    el.hidden = false;
    outputPanel.style.display = "flex";
  }

  function showGenerationResult(data) {
    setTimeout(() => window.nfShowPushedRepo && window.nfShowPushedRepo(lastGeneratedProjectName), 0);
    if (!data || !data.success) throw new Error((data && data.error) || 'Generation failed');
    const projectName = data.displayName || data.projectName;
    {
      lastStableCode = withReport(data.code, data);
      lastStableCode.aiStatus = data.aiStatus;
      lastGeneratedProjectName = data.projectName || projectName;

      // Switch agent chat history for new project
      switchAgentHistory();

      // persist to storage so we can restore later
      try {
        localStorage.setItem('nova_lastProject', JSON.stringify({
          name: lastGeneratedProjectName,
          code: lastStableCode,
          savedAt: Date.now()
        }));
      } catch (e) {
        console.warn('could not save project', e);
      }

      updateCodePanels(lastStableCode);
      updateGenerationInsights(lastStableCode);
      renderArchSummary(lastStableCode);
      setAiBanner(data.aiStatus || null);
      updatePreview(lastStableCode.html, lastStableCode.css, lastStableCode.js);

      // show generator output and preview tab by default
      showPanel('generator-panel');
      setActiveCodeTab('preview');

      outputPanel.style.display = "flex";
      const score = data.validation && data.validation.metrics ? ` (validation ${data.validation.metrics.validationScore}%)` : '';
      if (data.aiStatus && !data.aiStatus.ok) {
        notify(`${data.aiStatus.title}: the offline studio engine built this site${score}`, "error");
      } else {
        notify(`Website generated with ${data.engine}${score}`, "success");
      }
      refreshProjectList();
    }
  }

  generateBtn.addEventListener("click", e => {
    e.preventDefault();
    if (!isMutating) generateProject();
  });

  // restore last project from localStorage when page loads
  (function restoreLastProject() {
    try {
      const active = JSON.parse(sessionStorage.getItem('nova_activeJob') || 'null');
      if (active && active.id && Date.now() - (active.at || 0) < 20 * 60 * 1000) {
        // The page was reloaded while a build was running: pick it up again instead of showing an old project.
        showPanel('generator-panel');
        outputPanel.style.display = "flex";
        notify('Reconnected to the build that was running', 'info');
        followJob(active.id);
        return;
      }
      const saved = localStorage.getItem('nova_lastProject');
      if (saved) {
        const obj = JSON.parse(saved);
        if (obj && obj.code) {
          lastStableCode = obj.code;
          lastGeneratedProjectName = obj.name || null;
          updateCodePanels(lastStableCode);
          updateGenerationInsights(lastStableCode);
          updatePreview(lastStableCode.html, lastStableCode.css, lastStableCode.js);
          // show generator output and preview tab when restoring
          showPanel('generator-panel');
          setActiveCodeTab('preview');
          outputPanel.style.display = "flex";
          // Switch agent chat history for restored project
          switchAgentHistory();
          renderArchSummary(lastStableCode);
          if (window.nfShowPushedRepo) window.nfShowPushedRepo(lastGeneratedProjectName);
          // Sync the saved GitHub repo / Render deploy for this project from the server (quietly).
          if (obj.name) fetch(`${GENERATOR_API}/api/projects/${encodeURIComponent(obj.name)}`).then(r => r.json()).then(d => {
            if (!d || !d.success || obj.name !== lastGeneratedProjectName) return;
            if (d.github && window.nfSavePushedRepo) window.nfSavePushedRepo(obj.name, d.github, true);
            if (d.deploy && window.nfSaveDeploy) window.nfSaveDeploy(obj.name, d.deploy, true);
            if (window.nfShowPushedRepo) window.nfShowPushedRepo(obj.name);
          }).catch(() => {});
          const when = obj.savedAt ? new Date(obj.savedAt).toLocaleString() : 'an earlier session';
          setAiBanner({ ok: false, kind: 'restored', title: `Showing your last saved project "${obj.name || 'project'}"`,
            message: `This was restored from ${when}. It is not a new build; click Generate Website to build again.` });
          notify('Restored previous project', 'info');
        }
      }
    } catch (e) {
      console.warn('Failed to restore project from localStorage', e);
    }
  })();

  // load list of saved projects from backend (async)
  async function refreshProjectList() {
    try {
      const res = await fetch(`${GENERATOR_API}/api/projects`);
      const data = await res.json();
      if (data.success && Array.isArray(data.projects)) {
        // clear
        existingProjectsSelect.innerHTML = '<option value="">-- select project --</option>';
        const live = {};
        (data.details || []).forEach(d => { if (d && d.liveUrl) live[d.name] = d.liveUrl; });
        data.projects.forEach(name => {
          const opt = document.createElement('option');
          opt.value = name;
          opt.textContent = live[name] ? `● ${name}  (live)` : name;
          if (live[name]) opt.title = live[name];
          existingProjectsSelect.appendChild(opt);
        });
        if (data.projects.length) {
          existingProjectsGroup.style.display = 'block';
        }
      }
    } catch (e) {
      console.warn('could not fetch project list', e);
    }
  }

  if (loadProjectBtn) {
    loadProjectBtn.addEventListener('click', async () => {
      const name = existingProjectsSelect.value;
      if (!name) return;
      lockUI(true);
      try {
        const res = await fetch(`${GENERATOR_API}/api/projects/${encodeURIComponent(name)}`);
        const data = await res.json();
        if (!data.success || !data.code) throw new Error(data.error || 'no code');
        lastStableCode = withReport(data.code, data);
        lastGeneratedProjectName = data.projectName || name;
        updateCodePanels(lastStableCode);
        updateGenerationInsights(lastStableCode);
        updatePreview(lastStableCode.html, lastStableCode.css, lastStableCode.js);
        outputPanel.style.display = 'flex';
        // store locally too
        localStorage.setItem('nova_lastProject', JSON.stringify({name, code: data.code, savedAt: Date.now()}));
        // Switch agent chat history for loaded project
        switchAgentHistory();
        const st = data.aiStatus || (data.engine === 'template' || data.engine === 'studio'
          ? { ok: false, kind: 'restored', title: `"${name}" was built by the offline engine`, message: 'It is not AI-designed. Generate again for an AI-designed site.' }
          : (data.engine ? { ok: true, title: `"${name}" was designed by ${data.engine}${data.model ? ' (' + data.model + ')' : ''}`, message: 'Loaded from your saved projects.' } : null));
        setAiBanner(st);
        if (data.deploy && window.nfSaveDeploy) window.nfSaveDeploy(lastGeneratedProjectName, data.deploy, true);
        if (data.github && window.nfSavePushedRepo) window.nfSavePushedRepo(lastGeneratedProjectName, data.github, true);
        else if (window.nfShowPushedRepo) window.nfShowPushedRepo(lastGeneratedProjectName);
        if (lastStableCode) { lastStableCode.summary = data.summary; lastStableCode.siteType = data.siteType; lastStableCode.archetype = data.archetype; renderArchSummary(lastStableCode); }
        notify('Loaded project ' + name, 'success');
      } catch (err) {
        console.error(err);
        notify('Failed to load project', 'error');
      } finally {
        lockUI(false);
      }
    });
  }

  // refresh project list on load
  refreshProjectList();

  // =====================
  // BOT/IDEAS PANEL
  // =====================
  const IDEA_SEEDS = [
    {
      id: "ecommerce",
      title: "E-commerce Store",
      keywords: ["ecommerce", "e-commerce", "online store", "shop", "shopping", "cart", "checkout", "product"],
      tagline: "A focused online storefront with conversion-first flows.",
      users: [
        "Shoppers looking for a fast, trustworthy checkout",
        "Returning customers managing orders and wishlists",
        "Admins managing inventory, pricing, and promotions"
      ],
      pages: [
        "Home / category grid",
        "Product detail page",
        "Cart + checkout",
        "Account / orders / returns",
        "Search + filters",
        "FAQ + shipping policy"
      ],
      features: [
        "Product variants (size, color) and stock levels",
        "Promo codes and featured collections",
        "Reviews + ratings",
        "Saved addresses and quick re-order",
        "Email order confirmations"
      ],
      data: [
        "Product, Variant, Inventory",
        "Cart, CartItem, Order",
        "Customer, Address, Payment",
        "Promotion, Review"
      ],
      flows: [
        "Browse -> filter -> PDP -> add to cart -> checkout -> confirmation",
        "Account -> order history -> return request",
        "Admin -> add product -> set price -> publish"
      ],
      ops: [
        "Inventory alerts and low-stock rules",
        "Refunds and return management",
        "Fulfillment status updates"
      ],
      growth: [
        "SEO-friendly product URLs",
        "Abandoned cart reminder",
        "Related products and bundles"
      ],
      ideas: [
        "Subscription / refill option",
        "Live chat for pre-sale questions",
        "Gift cards and store credit"
      ],
      prompt: "Create a highly realistic, modern e-commerce website for [niche] that looks and feels like a professional, production-ready online store. Include comprehensive product listings with advanced filtering and search, detailed product pages with image galleries, reviews, and related products. Implement a fully functional shopping cart with quantity controls, persistent storage, and real-time updates. Build a secure, multi-step checkout process with address forms, payment options, and order confirmation. Add user authentication with login/register modals, account dashboards for order history and profile management. Include an admin panel for inventory management, order processing, and analytics. Use modern UI/UX with smooth animations, responsive design, loading states, progress indicators, and interactive elements. Ensure all features are working: add to cart animations, form validations, search autocomplete, wishlist functionality, and email notifications. Make it SEO-optimized with proper meta tags, fast loading, and mobile-first approach. Include trust elements like security badges, customer reviews, and live chat. The site should appear as if it's a real business with working progress bars, loading spinners, and dynamic content updates."
    },
    {
      id: "retail",
      title: "Retail Shop (Local + Online)",
      keywords: ["retail", "retail shop", "storefront", "boutique", "local store", "brick and mortar", "inventory", "pos"],
      tagline: "A hybrid retail experience that connects in-store and online.",
      users: [
        "Local shoppers checking availability before visiting",
        "Customers reserving items for pickup",
        "Store staff updating inventory and promotions"
      ],
      pages: [
        "Store homepage with featured items",
        "In-stock catalog with filters",
        "Store locator + hours",
        "Reserve / click-and-collect",
        "Events / new arrivals"
      ],
      features: [
        "Real-time stock and size availability",
        "Reserve online, pay in-store",
        "Staff picks and seasonal collections",
        "Integrated social proof and Instagram feed"
      ],
      data: [
        "Product, Inventory, StoreLocation",
        "Reservation, Customer",
        "Promotion, Event"
      ],
      flows: [
        "Find store -> browse stock -> reserve -> pickup",
        "New arrivals -> notification signup",
        "Admin -> update hours -> publish event"
      ],
      ops: [
        "Multi-location inventory sync",
        "Staff roles and approvals",
        "Promotion scheduling"
      ],
      growth: [
        "Local SEO + Google Maps embeds",
        "Email / SMS back-in-stock alerts",
        "Loyalty points for repeat visits"
      ],
      ideas: [
        "Community events calendar",
        "Consignment / trade-in flow",
        "Gift wrapping add-on"
      ],
      prompt: "Develop a sophisticated retail shop website for a local [store type] that seamlessly blends online and in-store experiences. Feature a dynamic homepage with hero banners, featured products, and promotional sections. Create an extensive product catalog with real-time inventory display, advanced filters by category/size/color, and search with autocomplete. Include store locator with interactive maps, hours display, and contact information. Implement a reserve-online-pickup system with inventory checking, reservation forms, and confirmation emails. Add sections for events, new arrivals, and staff picks with social media integration. Build user accounts for reservation history and preferences. Provide an admin dashboard for multi-location inventory management, staff scheduling, and promotion creation. Use cutting-edge design with parallax scrolling, hover effects, image zoom, and smooth transitions. Ensure all interactions work: live inventory updates, reservation confirmations, form submissions with validation, and responsive mobile layout. Include progress indicators for reservations, loading states for searches, and interactive elements throughout. Make it appear as a premium, operational retail business with professional photography, customer testimonials, and integrated payment options."
    },
    {
      id: "default",
      title: "Product / Service Website",
      keywords: [],
      tagline: "A clear, user-focused site with structured features and flows.",
      users: [
        "Primary customers who need a quick solution",
        "Returning users managing their account",
        "Admins managing content and operations"
      ],
      pages: [
        "Landing page with value prop",
        "Features / pricing",
        "FAQ + contact",
        "User account area"
      ],
      features: [
        "Clear onboarding CTA",
        "Responsive layout",
        "Testimonials and trust badges"
      ],
      data: [
        "User, Content, Plan",
        "Order / Subscription",
        "Support ticket"
      ],
      flows: [
        "Landing -> sign up -> onboarding",
        "Account -> settings -> support"
      ],
      ops: [
        "Basic CMS controls",
        "Role-based access"
      ],
      growth: [
        "SEO-ready pages",
        "Email capture"
      ],
      ideas: [
        "Referral program",
        "Live chat support"
      ],
      prompt: "Build a professional, fully functional website for [business] that demonstrates real-world quality and usability. Create an impactful landing page with compelling hero section, value propositions, and clear call-to-action buttons. Develop detailed features and pricing pages with interactive elements, testimonials, and comparison tables. Include a comprehensive FAQ section with expandable answers and a contact form with validation. Add user authentication and account management with dashboards, settings, and subscription handling. Implement modern design with smooth animations, gradient backgrounds, card layouts, and micro-interactions. Ensure all forms work with proper validation, success messages, and error handling. Add progress bars for multi-step processes, loading animations, and dynamic content updates. Make it mobile-responsive with hamburger menus, swipe gestures, and optimized layouts. Include SEO optimization, fast loading, and accessibility features. The site should feel like a legitimate business platform with working chat support, notification systems, and data persistence. Use professional color schemes, typography, and imagery to create a trustworthy, modern appearance."
    }
  ];

  function findIdeaSeed(text) {
    const lower = text.toLowerCase();
    for (const seed of IDEA_SEEDS) {
      if (!seed.keywords.length) continue;
      if (seed.keywords.some(k => lower.includes(k))) return seed;
    }
    return IDEA_SEEDS.find(s => s.id === "default");
  }

  function extractNiche(text) {
    const match = text.match(/for (a|an|the)?\s*([a-z0-9\s-]{3,})/i);
    if (match && match[2]) return match[2].trim();
    return null;
  }

  function renderSection(title, items) {
    if (!items || !items.length) return "";
    return `${title}\n- ${items.join("\n- ")}`;
  }

  function buildDetailedPrompt(seed, niche) {
    const target = niche || (seed.id === "retail" ? "your local store" : seed.id === "ecommerce" ? "your niche" : "your business");
    const title = niche ? `${seed.title} for ${niche}` : seed.title;

    const lines = [];
    lines.push(`Build a ${seed.title.toLowerCase()} website for ${target}.`);
    lines.push(`Primary goal: ${seed.tagline}`);
    lines.push(`Pages: ${seed.pages.join(", ")}.`);
    lines.push(`Core features: ${seed.features.join(", ")}.`);
    lines.push(`User flows: ${seed.flows.join("; ")}.`);
    lines.push(`Admin/Ops: ${seed.ops.join("; ")}.`);
    lines.push(`Data entities: ${seed.data.join(", ")}.`);
    lines.push(`Growth/SEO: ${seed.growth.join("; ")}.`);
    lines.push("Design: modern, mobile-first, fast loading, clear CTAs, and strong trust cues.");
    lines.push("Accessibility: semantic HTML, good contrast, keyboard-friendly components.");
    lines.push(`Brand context: ${title}.`);
    return lines.join("\n");
  }

  function buildIdeaResponse(text) {
    const seed = findIdeaSeed(text);
    const niche = extractNiche(text);
    const title = niche ? `${seed.title} for ${niche}` : seed.title;

    const lines = [];
    lines.push(`Idea Pack: ${title}`);
    lines.push(`Overview\n${seed.tagline}`);
    lines.push(renderSection("Target Users", seed.users));
    lines.push(renderSection("Core Pages", seed.pages));
    lines.push(renderSection("MVP Features", seed.features));
    lines.push(renderSection("Data Entities", seed.data));
    lines.push(renderSection("Key User Flows", seed.flows));
    lines.push(renderSection("Admin / Ops", seed.ops));
    lines.push(renderSection("Growth / SEO", seed.growth));
    lines.push(renderSection("Extra Ideas", seed.ideas));

    const detailedPrompt = buildDetailedPrompt(seed, niche);
    lines.push("Detailed Generator Prompt (copy/paste)\n" + detailedPrompt);
    lines.push("Questions to Clarify\n- What is the target customer and price range?\n- How many products or categories at launch?\n- Shipping, pickup, or both?\n- Do you need payments now or later?");

    return { response: lines.filter(Boolean).join("\n\n"), detailedPrompt };
  }

  function appendBotMessage(text, sender) {
    const div = document.createElement('div');
    div.className = 'message ' + sender;
    const bubble = document.createElement('div');
    bubble.className = 'bubble';
    bubble.textContent = text;
    div.appendChild(bubble);
    botMessages.appendChild(div);
    botMessages.scrollTop = botMessages.scrollHeight;
  }

  function appendPromptAction(promptText) {
    if (!promptText) return;
    const div = document.createElement('div');
    div.className = 'message bot';
    const bubble = document.createElement('div');
    bubble.className = 'bubble';
    const text = document.createElement('div');
    text.textContent = 'Use this prompt in Generate Your Website?';
    const btn = document.createElement('button');
    btn.className = 'button-secondary';
    btn.textContent = 'OK';
    btn.dataset.action = 'use-prompt';
    btn.dataset.prompt = promptText;
    bubble.appendChild(text);
    bubble.appendChild(btn);
    div.appendChild(bubble);
    botMessages.appendChild(div);
    botMessages.scrollTop = botMessages.scrollHeight;
  }

  function appendSystemMessage(text) {
    const div = document.createElement('div');
    div.className = 'message system';
    const bubble = document.createElement('div');
    bubble.className = 'bubble';
    bubble.textContent = text;
    div.appendChild(bubble);
    botMessages.appendChild(div);
    botMessages.scrollTop = botMessages.scrollHeight;
  }

  function appendImageMessage(src, caption, sender) {
    const div = document.createElement('div');
    div.className = 'message ' + sender;
    const bubble = document.createElement('div');
    bubble.className = 'bubble image-bubble';
    const img = document.createElement('img');
    img.src = src;
    img.alt = caption || "uploaded image";
    bubble.appendChild(img);
    if (caption) {
      const cap = document.createElement('div');
      cap.style.marginTop = '0.4rem';
      cap.textContent = caption;
      bubble.appendChild(cap);
    }
    div.appendChild(bubble);
    botMessages.appendChild(div);
    botMessages.scrollTop = botMessages.scrollHeight;
  }

  function showTyping() {
    const div = document.createElement('div');
    div.className = 'message bot';
    div.id = 'botTyping';
    const bubble = document.createElement('div');
    bubble.className = 'bubble';
    bubble.innerHTML = '<span class="typing-indicator"><span></span><span></span><span></span></span>';
    div.appendChild(bubble);
    botMessages.appendChild(div);
    botMessages.scrollTop = botMessages.scrollHeight;
  }

  function hideTyping() {
    const t = document.getElementById('botTyping');
    if (t) t.remove();
  }

  function basicImageInsight() {
    return "I cant truly analyze images without an API, but tell me what you want to build from it and Ill draft ideas, structure, and prompts around your description.";
  }

  function smallTalkReply(text) {
    const lower = text.toLowerCase();
    if (/(hi|hello|hey|yo)\b/.test(lower)) return "Hey! Tell me what youre building and Ill shape it into a clear plan.";
    if (/(thanks|thank you)/.test(lower)) return "Youre welcome! Want me to refine the idea or turn it into a generator prompt?";
    if (/(who are you|what are you)/.test(lower)) return "Im NovaForges local idea assistant. I cant call external APIs, but I can craft detailed plans, prompts, and structure.";
    if (/(can you help|help me)/.test(lower)) return "Absolutely. Describe the project or paste a rough idea, and Ill structure it.";
    return null;
  }

  function generalizeIdea(text) {
    const seed = findIdeaSeed(text);
    const { response, detailedPrompt } = buildIdeaResponse(text);
    return { seed, pack: response, detailedPrompt };
  }

  function followupQuestions(seed) {
    const base = [
      "Do you want payments now or later?",
      "Any preferred style (minimal, bold, luxury, playful)?",
      "Target audience and price point?"
    ];
    if (seed.id === "ecommerce") {
      base.push("Physical shipping or digital products?");
    }
    if (seed.id === "retail") {
      base.push("Single location or multiple stores?");
    }
    return base.slice(0, 4);
  }

  function buildChatPayload(text) {
    const smallTalk = smallTalkReply(text);
    if (smallTalk) return { response: smallTalk, detailedPrompt: null };

    const { seed, pack, detailedPrompt } = generalizeIdea(text);
    const questions = followupQuestions(seed);
    return {
      response: `${pack}\n\nIf you want, answer these:\n- ${questions.join("\n- ")}`,
      detailedPrompt
    };
  }

  function injectPromptIntoGenerator(promptText) {
    if (!descriptionTextarea || !promptText) return;
    descriptionTextarea.value = promptText;
    showPanel('generator-panel');
    descriptionTextarea.focus();
    notify(' Detailed prompt added to Generate Your Website', 'success');
  }

  function sendBotMessage(message, options = {}) {
    const msg = (message || botInput.value).trim();
    if (!msg) return;
    appendBotMessage(msg, 'user');
    botInput.value = '';
    showTyping();
    setTimeout(() => {
      hideTyping();
      const { response, detailedPrompt } = buildChatPayload(msg);
      appendBotMessage(response, 'bot');
      if (options.showPromptAction && detailedPrompt) {
        appendPromptAction(detailedPrompt);
      }
    }, 550);
  }

  if (botSendBtn) {
    botSendBtn.addEventListener('click', sendBotMessage);
    botInput.addEventListener('keydown', e => {
      if (e.key === 'Enter') {
        e.preventDefault();
        sendBotMessage();
      }
    });
  }

  if (botClearBtn) {
    botClearBtn.addEventListener('click', () => {
      botMessages.innerHTML = '';
      appendSystemMessage('Chat cleared.');
    });
  }

  if (botSuggestions) {
    botSuggestions.addEventListener('click', e => {
      const chip = e.target.closest('.suggestion-chip');
      if (!chip) return;
      const suggestion = chip.dataset.suggestion || chip.textContent;
      sendBotMessage(suggestion, { showPromptAction: true });
    });
  }

  if (botMessages) {
    botMessages.addEventListener('click', e => {
      const btn = e.target.closest('button[data-action="use-prompt"]');
      if (!btn) return;
      const promptText = btn.dataset.prompt;
      injectPromptIntoGenerator(promptText);
    });
  }

  if (botImageInput) {
    botImageInput.addEventListener('change', e => {
      const file = e.target.files && e.target.files[0];
      if (!file) return;
      const reader = new FileReader();
      reader.onload = () => {
        appendImageMessage(reader.result, file.name, 'user');
        showTyping();
        setTimeout(() => {
          hideTyping();
          appendBotMessage(basicImageInsight(), 'bot');
        }, 600);
      };
      reader.readAsDataURL(file);
      botImageInput.value = '';
    });
  }

  // =====================
  // UPLOAD PANEL
  // =====================
  if (uploadInput) {
    uploadInput.addEventListener('change', async e => {
      const file = e.target.files[0];
      if (!file) return;
      try {
        const z = await JSZip.loadAsync(file);
        const list = [];
        z.forEach((path, f) => list.push(path));
        uploadList.innerHTML = '<ul>' + list.map(f => `<li>${f}</li>`).join('') + '</ul>';
      } catch (err) {
        uploadList.textContent = 'Failed to read zip file.';
      }
    });
  }

  // =====================
  // ADD FEATURE (GLITCH-PROOF + SAFE ROLLBACK)
  // =====================
    function classifyModificationMode(message = "") {
    const text = String(message || "").toLowerCase();
    if (/(fix|bug|error|broken|not working)/.test(text)) return "bugfix";
    if (/(replace|swap|change this|replace this)/.test(text)) return "replace";
    if (/(refactor|clean code|optimize)/.test(text)) return "refactor";
    if (/(ui|design|style|responsive|modern)/.test(text)) return "ui";
    if (/(auth|login|signup|logout|profile)/.test(text)) return "auth";
    if (/(order|cart|history|database|backend|api|route)/.test(text)) return "data";
    return "feature";
  }

  const agentUndoBtn = document.getElementById('agentUndoBtn');
  if (agentUndoBtn) {
    agentUndoBtn.addEventListener('click', async () => {
      if (!lastGeneratedProjectName || isMutating) return;
      agentUndoBtn.disabled = true;
      try {
        const res = await fetch(`${GENERATOR_API}/api/projects/${encodeURIComponent(lastGeneratedProjectName)}/undo`, { method: 'POST' });
        const data = await res.json().catch(() => ({}));
        if (!data.success || !data.code) throw new Error(data.error || `HTTP ${res.status}`);
        const merged = normalizeCodeResponse(data.code);
        lastStableCode = merged;
        try { localStorage.setItem('nova_lastProject', JSON.stringify({ name: lastGeneratedProjectName, code: lastStableCode })); } catch (e) {}
        updateCodePanels(merged);
        updateGenerationInsights(merged);
        updatePreview(merged.html, merged.css, merged.js);
        const msg = data.assistantMessage + (data.remaining ? ` (${data.remaining} more step${data.remaining > 1 ? 's' : ''} can be undone)` : '');
        notify(msg, 'success');
        try { appendAgentMessage('↶ ' + msg, 'agent'); } catch (e) {}
      } catch (err) {
        notify('Undo: ' + err.message, 'error');
      } finally {
        agentUndoBtn.disabled = false;
      }
    });
  }

  async function addFeature(featureDescription) {
    if (!lastGeneratedProjectName || isMutating) return;
    if (!featureDescription?.trim()) return;

    lockUI(true, "feature");

    try {
      const mode = classifyModificationMode(featureDescription);
      let res = await fetch(`${GENERATOR_API}/api/copilot-modify`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
          projectName: lastGeneratedProjectName,
          instruction: featureDescription,
          mode
        })
      });

      let data;
      try { data = await res.json(); }
      catch (e) { throw new Error(`The NovaForge server returned an error (HTTP ${res.status}). Check the backend terminal.`); }
      if (!data.success || !data.code) {
        if (data.aiStatus) setAiBanner(Object.assign({ ok: false }, data.aiStatus, { fallback: 'Copilot made no changes; your site is unchanged.' }));
        throw new Error(data.error || "Invalid feature response");
      }

      const mergedCode = normalizeCodeResponse(data.code);
      lastStableCode = mergedCode;

      try {
        localStorage.setItem('nova_lastProject', JSON.stringify({
          name: lastGeneratedProjectName,
          code: lastStableCode
        }));
      } catch (e) {
        console.warn('could not update project storage', e);
      }

      updateCodePanels(mergedCode);
      updateGenerationInsights(mergedCode);
      updatePreview(mergedCode.html, mergedCode.css, mergedCode.js);

      notify(data.assistantMessage || "Copilot update applied successfully!", "success");

    } catch (err) {
      console.error(err);
      notify("Copilot update failed: " + err.message, "error");
      try { appendAgentMessage(err.message, "agent"); } catch (e2) {}

      if (lastStableCode) {
        updateCodePanels(lastStableCode);
        updateGenerationInsights(lastStableCode);
        updatePreview(
          lastStableCode.html,
          lastStableCode.css,
          lastStableCode.js
        );
      }
    } finally {
      lockUI(false, "feature");
    }
  }

  function insertImageTagIntoHtml(html, src, featureDescription = "Uploaded image") {
    try {
      const parser = new DOMParser();
      const doc = parser.parseFromString(html, "text/html");

      const img = doc.createElement('img');
      img.src = src;
      img.alt = featureDescription;
      img.style.maxWidth = '100%';
      img.style.display = 'block';
      img.style.margin = '1rem auto';

      const lower = featureDescription.toLowerCase();
      const setBackground = (el) => {
        el.style.backgroundImage = `url(${src})`;
        el.style.backgroundSize = 'cover';
        el.style.backgroundPosition = 'center';
        el.style.backgroundRepeat = 'no-repeat';
        // keep text legible
        if (!el.style.color) {
          el.style.color = '#ffffff';
        }
      };

      if (lower.includes('background')) {
        // Prefer explicit target blocks when found
        let target = doc.querySelector('main, .hero, header, .banner, .jumbotron');
        if (!target) target = doc.body;
        setBackground(target);

        // optionally hide existing no-longer needed default image elements
        const existingImgs = target.querySelectorAll('img');
        existingImgs.forEach(i => {
          if (i.src && i.src !== src) {
            i.style.display = 'none';
          }
        });

        return '<!DOCTYPE html>\n' + doc.documentElement.outerHTML;
      }

      const tryReplaceNamedImage = () => {
        const named = lower.match(/named\s+["']?([a-zA-Z0-9_-]+)["']?/);
        if (!named) return false;
        const needle = named[1].trim().toLowerCase();
        const candidate = Array.from(doc.querySelectorAll('img')).find(i => {
          const alt = (i.alt || '').toLowerCase();
          const srcVal = (i.src || '').toLowerCase();
          return alt.includes(needle) || srcVal.includes(needle) || (i.id || '').toLowerCase() === needle || (i.className || '').toLowerCase().includes(needle);
        });
        if (candidate) {
          candidate.src = src;
          candidate.alt = featureDescription;
          return true;
        }
        return false;
      };

      const tryReplaceAnyImage = () => {
        const existing = doc.querySelector('img');
        if (existing) {
          existing.src = src;
          existing.alt = featureDescription;
          return true;
        }
        return false;
      };

      const targetZones = {
        header: 'header',
        hero: '.hero, .hero-section',
        banner: '.banner',
        footer: 'footer'
      };

      if (lower.includes('replace') || lower.includes('swap')) {
        if (tryReplaceNamedImage() || tryReplaceAnyImage()) {
          return '<!DOCTYPE html>\n' + doc.documentElement.outerHTML;
        }
      }

      for (const key in targetZones) {
        if (lower.includes(key)) {
          const selector = targetZones[key];
          const section = doc.querySelector(selector);
          if (section) {
            setBackground(section);
            return '<!DOCTYPE html>\n' + doc.documentElement.outerHTML;
          }
        }
      }

      const findKeyword = () => {
        const match = lower.match(/(?:at|for|in)\s+([^.,\n]+)/);
        return match ? match[1].trim() : null;
      };

      const keyword = findKeyword();
      const findClosestElement = (text) => {
        if (!text) return null;
        const normalized = text.trim().toLowerCase();
        let best = null;
        let bestScore = Infinity;
        const walker = doc.createTreeWalker(doc.body, NodeFilter.SHOW_TEXT, null, false);
        while (walker.nextNode()) {
          const node = walker.currentNode;
          const value = node.textContent.trim();
          if (!value) continue;
          const lowerValue = value.toLowerCase();
          if (lowerValue.includes(normalized)) {
            const length = value.length;
            if (length < bestScore) {
              bestScore = length;
              best = node.parentElement;
            }
          }
        }
        return best;
      };

      const target = keyword ? findClosestElement(keyword) : null;

      const findCardContainer = (el) => {
        if (!el) return null;
        const patterns = /(card|hotel|listing|property|item|tile|panel|box|container)/i;
        let node = el;
        for (let i = 0; i < 6 && node; i += 1) {
          if (node.className && patterns.test(node.className)) {
            return node;
          }
          if (node.tagName && /article|section|aside|div/i.test(node.tagName)) {
            if (node.getAttribute('role') === 'article' || node.getAttribute('role') === 'region') {
              return node;
            }
          }
          node = node.parentElement;
        }
        return el.parentElement || el;
      };

      const replaceExistingImage = (el) => {
        if (!el) return false;
        const existing = el.querySelector('img');
        if (existing) {
          existing.src = src;
          existing.alt = featureDescription;
          return true;
        }
        return false;
      };

      let inserted = false;
      if (target) {
        const container = findCardContainer(target);
        if (container) {
          inserted = replaceExistingImage(container);
          if (!inserted) {
            container.insertBefore(img, container.firstChild);
            inserted = true;
          }
        }
      }

      if (!inserted) {
        const main = doc.querySelector('main');
        const body = doc.body || doc.getElementsByTagName('body')[0];
        if (main) {
          main.appendChild(img);
        } else if (body) {
          body.appendChild(img);
        } else {
          doc.documentElement.appendChild(img);
        }
      }

      return '<!DOCTYPE html>\n' + doc.documentElement.outerHTML;
    } catch (e) {
      console.warn('Failed to inject image into HTML for preview', e);
      return html;
    }
  }

  async function addFeatureWithImage(featureDescription, imageData) {
    if (!lastGeneratedProjectName || isMutating) return;
    if (!featureDescription?.trim()) return;

    lockUI(true, "feature");

    try {
      console.log('Sending image feature request to backend...');
      console.log('Feature:', featureDescription);
      console.log('Image data length:', imageData.length);

      const res = await fetch(`${GENERATOR_API}/api/add-feature-with-image`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
          projectName: lastGeneratedProjectName,
          featureDescription,
          imageData
        })
      });

      console.log('Backend response status:', res.status);

      if (!res.ok) {
        const errorText = await res.text();
        console.error('Backend error:', errorText);
        throw new Error(`Backend error: ${res.status} - ${errorText}`);
      }

      const data = await res.json();
      console.log('Backend response:', data);

      if (!data.success || !data.code) {
        throw new Error(data.error || "Invalid feature response");
      }

      const mergedCode = normalizeCodeResponse(data.code);

      // Backend now applies deterministic placement. Preview-side fallback only if image is still missing.
      if (imageData && !mergedCode.html.includes(imageData)) {
        mergedCode.html = insertImageTagIntoHtml(mergedCode.html, imageData, featureDescription);
      }

      lastStableCode = mergedCode;

      // update persisted storage as well
      try {
        localStorage.setItem('nova_lastProject', JSON.stringify({
          name: lastGeneratedProjectName,
          code: lastStableCode
        }));
      } catch (e) {
        console.warn('could not update project storage', e);
      }

      updateCodePanels(mergedCode);
      updateGenerationInsights(mergedCode);
      updatePreview(mergedCode.html, mergedCode.css, mergedCode.js);
      setActiveCodeTab('preview');

      notify(" Image feature added successfully!", "success");

    } catch (err) {
      console.error('addFeatureWithImage error:', err);
      notify(` Image feature failed: ${err.message}`, "error");

      if (lastStableCode) {
        updateCodePanels(lastStableCode);
        updateGenerationInsights(lastStableCode);
        updatePreview(
          lastStableCode.html,
          lastStableCode.css,
          lastStableCode.js
        );
      }
    } finally {
      lockUI(false, "feature");
    }
  }

  agentBtn.addEventListener("click", () => {
    // open chat modal when clicking agent button
    if (!lastGeneratedProjectName || isMutating) return;
    agentModal.classList.remove('hidden');
    agentInput.focus();
  });

  // chat modal close
  if (agentCloseBtn) {
    agentCloseBtn.addEventListener('click', () => {
      agentModal.classList.add('hidden');
    });
  }

  // send message
  if (agentSendBtn) {
    agentSendBtn.addEventListener('click', async () => {
      const msg = agentInput.value.trim();
      const imageFile = agentImageInput.files[0];

      if (!msg && !imageFile) return;

      // Handle image display
      let imageData = null;
      if (imageFile) {
        try {
          imageData = await readFileAsDataURL(imageFile);
          appendAgentMessage(msg, 'user', imageData);
          agentImageInput.value = ''; // Clear the file input
        } catch (error) {
          appendAgentMessage(`Error loading image: ${error.message}`, 'agent');
          return; // Don't proceed with processing
        }
      } else {
        appendAgentMessage(msg, 'user');
      }

      agentInput.value = '';

      // Process the message (with or without image)
      await processAgentMessage(msg, imageData);
    });
  }

  // Allow sending message with Enter key
  if (agentInput) {
    agentInput.addEventListener('keydown', (e) => {
      if (e.key === 'Enter' && !e.shiftKey) {
        e.preventDefault();
        agentSendBtn.click();
      }
    });
  }

  function readFileAsDataURL(file) {
    return new Promise((resolve, reject) => {
      // Check file size (limit to 5MB to avoid API issues)
      const maxSize = 5 * 1024 * 1024; // 5MB
      if (file.size > maxSize) {
        reject(new Error('Image file is too large. Please choose an image smaller than 5MB.'));
        return;
      }

      const reader = new FileReader();
      reader.onload = () => resolve(reader.result);
      reader.onerror = reject;
      reader.readAsDataURL(file);
    });
  }

    async function processAgentMessage(message, imageData) {
    try {
      if (!lastGeneratedProjectName) {
        appendAgentMessage('Please generate or load a project first so I can modify it.', 'agent');
        return;
      }

      const imageCommands = ['add this image', 'replace this image', 'use this image', 'include this image', 'add image', 'replace image', 'use image', 'include image'];
      const hasImageCommand = imageCommands.some(cmd => message.toLowerCase().includes(cmd));
      const mode = classifyModificationMode(message);

      if (imageData) {
        let featureDescription = message.trim();
        if (!featureDescription || !hasImageCommand) {
          featureDescription = message.trim() || "Add this image to the website";
        }

        const processingMsg = appendAgentMessage(`Copilot (${mode}) is applying image changes...`, 'agent');
        await addFeatureWithImage(featureDescription, imageData);
        processingMsg.remove();
        appendAgentMessage('Copilot applied image modification successfully.', 'agent');
      } else {
        const processingMsg = appendAgentMessage(`Copilot (${mode}) is updating your project...`, 'agent');
        await addFeature(message);
        processingMsg.remove();
        appendAgentMessage('Copilot update completed. Review preview and code tabs.', 'agent');
      }
    } catch (error) {
      console.error('Error processing agent message:', error);
      appendAgentMessage(`Copilot update failed: ${error.message || 'Please try again.'}`, 'agent');
    }
  }

  function appendAgentMessage(text, type, imageData = null, save = true) {
    const div = document.createElement('div');
    div.className = 'message ' + type;

    if (imageData) {
      const img = document.createElement('img');
      img.src = imageData;
      img.style.maxWidth = '200px';
      img.style.maxHeight = '200px';
      img.style.borderRadius = '8px';
      img.style.marginBottom = '0.5rem';
      div.appendChild(img);
    }

    if (text) {
      const textDiv = document.createElement('div');
      textDiv.textContent = text;
      div.appendChild(textDiv);
    }

    agentMessages.appendChild(div);
    agentMessages.scrollTop = agentMessages.scrollHeight;

    if (save) {
      saveAgentHistory();
    }

    return div; // Return the message element for potential removal
  }

  // =====================
  // CODE DISPLAY
  // =====================
  function updateCodePanels(code) {
    if (outputPanel) outputPanel.classList.add('has-output');
    setHighlighted("html", code.html, "html");
    setHighlighted("css", code.css, "css");
    setHighlighted("js", code.js, "javascript");
    setHighlighted("backend", code.backend || "" , "python");
  }

  function setHighlighted(lang, code, prismLang) {
    const el = document.getElementById(`${lang}-code`);
    if (!el) return;
    el.innerHTML = Prism.highlight(code || "", Prism.languages[prismLang], prismLang);
  }

  // =====================
  // NOTIFY
  // =====================
  function notify(msg, type = "info") {
    const host = document.getElementById('toastHost') || document.body;
    const n = document.createElement("div");
    n.className = `toast ${type}`;
    n.textContent = String(msg || '').trim();
    host.appendChild(n);
    setTimeout(() => { n.classList.add('leaving'); setTimeout(() => n.remove(), 300); }, 4200);
  }

  // =====================
  // DOWNLOAD PROJECT
  // =====================
  if (downloadBtn) {
    downloadBtn.addEventListener('click', async () => {
      if (!lastGeneratedProjectName) {
        alert('Generate a project first before downloading.');
        return;
      }
      try {
        const res = await fetch(`${GENERATOR_API}/api/projects/${encodeURIComponent(lastGeneratedProjectName)}/download`);
        if (!res.ok) throw new Error(`HTTP ${res.status}`);
        const blob = await res.blob();
        saveAs(blob, `${lastGeneratedProjectName}.zip`);
        notify('Project zip downloaded', 'success');
      } catch (err) {
        console.error('Download failed', err);
        notify('Download failed: ' + err.message, 'error');
      }
    });
  }

  // =====================
  // DEPLOY (ONE-CLICK RENDER)
  // =====================
  const deployStatusEl = document.getElementById('deployStatus');
  let deployPollInterval = null;

  function setDeployStatus(text, type = 'info') {
    if (!deployStatusEl) return;
    deployStatusEl.textContent = text;
    deployStatusEl.className = `deploy-status ${type}`;
  }

async function startDeployPolling(serviceId, deployId, fallbackUrl) {
  // Polls Render until the deploy is live or fails. Transient errors (network, rate limit) are retried,
  // and every update is saved with the project so a reload picks the deploy up again.
  const project = lastGeneratedProjectName;
  const MAX_POLL_TIME = 900000; // 15 minutes (a first Render build can take a while)
  const POLL_INTERVAL = 6000;
  const MAX_ATTEMPTS = 150;  // hard stop as well as the time limit
  const startTime = Date.now();
  let errors = 0, attempts = 0;
  // Never run two status loops for the same project (e.g. Deploy clicked while a resumed check is running)
  window.__nfPolling = window.__nfPolling || {};
  const token = Symbol('poll');
  window.__nfPolling[project] = token;
  const labels = {
    created: 'Service created, waiting for the first build', queued: 'Queued', build_in_progress: 'Building',
    update_in_progress: 'Deploying', pre_deploy_in_progress: 'Pre-deploy step', live: 'Live',
    build_failed: 'Build failed', update_failed: 'Update failed', pre_deploy_failed: 'Pre-deploy failed',
    canceled: 'Canceled', deactivated: 'Deactivated', suspended: 'Suspended on Render (resume it in the dashboard or click Deploy again)'
  };
  window.nfSaveDeploy(project, { serviceId, deployId, url: fallbackUrl, status: 'started' });
  while (Date.now() - startTime < MAX_POLL_TIME && attempts++ < MAX_ATTEMPTS) {
    await new Promise(r => setTimeout(r, POLL_INTERVAL));
    if (project !== lastGeneratedProjectName || window.__nfPolling[project] !== token) return; // user switched project; it resumes when they come back
    const url = new URL('/api/deploy-status', GENERATOR_API);
    url.searchParams.set('service_id', serviceId);
    if (deployId) url.searchParams.set('deploy_id', deployId);
    if (project) url.searchParams.set('project', project);
    const headers = sessionRenderKey ? { 'X-Render-Api-Key': sessionRenderKey } : {};
    let data = null;
    try {
      const resp = await fetch(url.toString(), { headers });
      data = await resp.json().catch(() => null);
      if (!resp.ok || !data || !data.success) throw new Error((data && data.error) || `HTTP ${resp.status}`);
      errors = 0;
    } catch (e) {
      errors += 1;
      if (/api key|401/i.test(e.message) || errors >= 6) throw e;
      setDeployStatus(`Render: checking status again (${e.message})`, 'info');
      continue;
    }
    const status = String(data.status || 'unknown');
    if (data.deployId) deployId = data.deployId;
    const liveUrl = data.url || fallbackUrl;
    const mins = Math.floor((Date.now() - startTime) / 60000), secs = Math.floor((Date.now() - startTime) / 1000) % 60;
    window.nfSaveDeploy(project, { serviceId, deployId, url: liveUrl, status });
    if (status === 'live') {
      notify('Your site is live!', 'success');
      return;
    }
    if (/failed|canceled|deactivated|suspended/.test(status)) {
      throw new Error(`Render: ${labels[status] || status}. Open the Render dashboard for the build logs.`);
    }
    setDeployStatus(`Render: ${labels[status] || status}… (${mins}m ${secs}s)`, 'info');
  }
  setDeployStatus('Deployment is taking long. Check https://dashboard.render.com', 'info');
}
window.nfResumeDeploy = (name) => {
  const d = window.nfGetDeploy(name);
  if (d && d.serviceId && d.status === 'live') {
    // A saved "Live" can go stale (e.g. the service was suspended): check it once per tab, not on every reload.
    const flag = 'nova_liveChecked_' + name;
    try { if (sessionStorage.getItem(flag)) return; sessionStorage.setItem(flag, '1'); } catch (e) { return; }
    const u = new URL('/api/deploy-status', GENERATOR_API);
    u.searchParams.set('service_id', d.serviceId); u.searchParams.set('project', name);
    if (d.deployId) u.searchParams.set('deploy_id', d.deployId);
    fetch(u.toString(), { headers: sessionRenderKey ? { 'X-Render-Api-Key': sessionRenderKey } : {} })
      .then(r => r.json()).then(x => {
        if (x && x.success && x.status && x.status !== 'live' && name === lastGeneratedProjectName)
          window.nfSaveDeploy(name, { status: x.status, error: x.status === 'suspended' ? 'you suspended it on Render; click Deploy to resume and redeploy it' : null });
      }).catch(() => {});
    return;
  }
  if (!d || !d.serviceId || d.status === 'live' || /failed|canceled|deactivated|suspended/.test(d.status || '')) return;
  if (window.__nfPolling && window.__nfPolling[name]) return; // already checking
  startDeployPolling(d.serviceId, d.deployId, d.url).catch(err => setDeployStatus(`Deployment failed: ${err.message}`, 'error'));
};

deployBtn.addEventListener("click", async () => {
  if (!lastGeneratedProjectName) {
    alert("Generate a project first.");
    return;
  }
  // The server also remembers the pushed repo per project, so this works after a page reload.
  const repo = (window.nfGetPushedRepo && window.nfGetPushedRepo(lastGeneratedProjectName)) || '';

  const callDeploy = async () => {
    const headers = { "Content-Type": "application/json" };
    if (sessionRenderKey) headers['X-Render-Api-Key'] = sessionRenderKey;
    const resp = await fetch(`${GENERATOR_API}/api/deploy`, {
      method: "POST", headers,
      body: JSON.stringify({ projectName: lastGeneratedProjectName, repo })
    });
    const data = await resp.json().catch(() => ({}));
    return { resp, data };
  };

  try {
    setDeployStatus(repo ? "Preparing and deploying to Render..." : "Preparing deployment files...", 'info');
    let { resp, data } = await callDeploy();
    if (resp.status === 401 && /render/i.test(data.error || '')) {
      const key = prompt("Enter your Render API key (https://dashboard.render.com/account/api-tokens).\nIt is kept only in this browser tab until you close it.");
      if (!key) { setDeployStatus('Deployment cancelled: Render API key required.', 'info'); return; }
      sessionRenderKey = key.trim();
      try { sessionStorage.setItem('nova_renderKey', sessionRenderKey); } catch (e) {}
      ({ resp, data } = await callDeploy());
    }
    if (!resp.ok || !data.success) throw new Error(data.error || `HTTP ${resp.status}`);
    if (data.status === 'prepared') {
      setDeployStatus("Deployment files prepared (server.py, requirements.txt, render.yaml). Use 'Push to GitHub', then Deploy again to go live on Render.", 'info');
      return;
    }
    setDeployStatus(`Deployment started on Render for ${data.repo || 'your repo'}…` + (data.database
      ? ' Customers, orders and messages will be saved in your own database.'
      : (window.nfAuth && window.nfAuth.enabled ? ' Tip: connect "My database" in your profile so this site keeps its data after restarts.' : '')), 'info');
    window.nfSaveDeploy(lastGeneratedProjectName, { serviceId: data.service_id, deployId: data.deploy_id,
      url: data.service_url, dashboard: data.dashboard, status: 'started' });
    await startDeployPolling(data.service_id, data.deploy_id, data.service_url);
  } catch (err) {
    console.error("Deployment error:", err);
    setDeployStatus(`Deployment failed: ${err.message}`, 'error');
    // Record the failure so an old "Live" card is never shown for a deploy that did not go through.
    if (window.nfGetDeploy(lastGeneratedProjectName)) window.nfSaveDeploy(lastGeneratedProjectName, { status: 'failed', error: err.message }, true);
    setDeployStatus(`Deployment failed: ${err.message}`, 'error');
  }
});

  // =====================
  // PUSH TO GITHUB (TRACK REPO)
  // =====================
  let lastGithubUsername = null;
  let lastGithubRepo = null;

  if (pushGithubBtn) {
    pushGithubBtn.addEventListener("click", () => {
      if (!lastGeneratedProjectName) {
        alert("Generate a project before pushing to GitHub.");
        return;
      }
      // Prefill from the last push of this project (the token is never stored)
      const prev = window.nfGetPushedInfo ? window.nfGetPushedInfo(lastGeneratedProjectName) : null;
      githubUsername.value = prev && prev.owner ? prev.owner : '';
      githubRepoName.value = prev && prev.repo ? prev.repo.split('/')[1] : (lastGeneratedProjectName || '');
      githubToken.value = '';
      githubMessage.textContent = '';
      githubMessage.className = 'github-message';
      setGithubMode(window.nfAuth && window.nfAuth.canGithub && !ghManualChosen ? 'signin' : 'manual');

      // Open modal
      githubModal.classList.remove('hidden');
      (ghMode === 'manual' ? githubUsername : githubRepoName).focus();
    });
  }

  // Sign in with GitHub (Firebase) instead of pasting a token; the token form stays as a fallback.
  let ghMode = 'manual', ghManualChosen = false, ghAccess = null;
  function setGithubMode(mode) {
    ghMode = mode;
    const box = document.getElementById('githubSignIn');
    const manual = document.getElementById('githubManual');
    if (box) box.hidden = mode !== 'signin';
    if (manual) manual.hidden = mode === 'signin';
    if (box) box.classList.toggle('connected', !!ghAccess);
    const st = document.getElementById('githubSignInState');
    if (st) st.textContent = ghAccess
      ? `✓ Signed in to GitHub${ghAccess.login ? ' as ' + ghAccess.login : ''}. The repository is created in this account.`
      : 'No token needed: GitHub asks once for permission to create and update your repositories.';
  }
  async function connectGithub() {
    showGithubMessage('Waiting for the GitHub window…', 'info');
    ghAccess = await window.nfAuth.githubAccess();
    if (ghAccess.login) githubUsername.value = ghAccess.login;
    setGithubMode('signin');
    showGithubMessage('', '');
  }
  document.getElementById('githubSignInBtn')?.addEventListener('click', async () => {
    try { await connectGithub(); } catch (err) { showGithubMessage(err.message, 'error'); }
  });
  document.getElementById('githubUseToken')?.addEventListener('click', () => {
    ghManualChosen = true;
    setGithubMode('manual');
    githubUsername.focus();
  });

  // GitHub Modal - Close button
  if (githubCloseBtn) {
    githubCloseBtn.addEventListener('click', () => {
      githubModal.classList.add('hidden');
    });
  }

  // GitHub Modal - Cancel button
  if (githubCancelBtn) {
    githubCancelBtn.addEventListener('click', () => {
      githubModal.classList.add('hidden');
    });
  }

  // GitHub Modal - Submit button
  if (githubSubmitBtn) {
    githubSubmitBtn.addEventListener('click', async () => {
      const repo = githubRepoName.value.trim();
      if (ghMode === 'signin' && !ghAccess) {
        // first push: open the GitHub window from this click (pop-ups need a user action)
        try { await connectGithub(); } catch (err) { showGithubMessage(err.message, 'error'); return; }
      }
      const username = ghMode === 'signin' ? (ghAccess.login || 'me') : githubUsername.value.trim();
      const token = ghMode === 'signin' ? ghAccess.token : githubToken.value.trim();

      // Validation
      if (!username) {
        showGithubMessage('Please enter your GitHub username.', 'error');
        githubUsername.focus();
        return;
      }
      if (!repo) {
        showGithubMessage('Please enter the repository name.', 'error');
        githubRepoName.focus();
        return;
      }
      if (!token) {
        showGithubMessage('Please enter your personal access token.', 'error');
        githubToken.focus();
        return;
      }

      // Push to GitHub
      githubSubmitBtn.disabled = true;
      showGithubMessage('Pushing to GitHub...', 'info');

      try {
        const res = await fetch(`${GENERATOR_API}/api/push-github`, {
          method: "POST",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify({
            projectName: lastGeneratedProjectName,
            githubUsername: username,
            repoName: repo,
            token: token
          })
        });
        const data = await res.json();
        if (!data.success) {
          if (ghMode === 'signin' && res.status === 401) ghAccess = null;  // GitHub access revoked/expired: ask again next time
          throw new Error(data.error || "Unknown error");
        }
        showGithubMessage(`Pushed to ${data.repoUrl}${data.note ? ' — ' + data.note : ''}`, 'success');
        lastGithubUsername = (data.repo || '').split('/')[0] || username;
        lastGithubRepo = data.repoNameSanitized || repo.replace(/\s+/g, '-');
        window.nfSavePushedRepo(lastGeneratedProjectName, data);
        // Close modal after success (longer when there is a note to read)
        setTimeout(() => {
          githubModal.classList.add('hidden');
          notify("Project pushed to GitHub!", "success");
        }, data.note ? 5000 : 1500);
      } catch (err) {
        console.error(err);
        showGithubMessage(`Git push failed: ${err.message}`, 'error');
      } finally {
        githubSubmitBtn.disabled = false;
      }
    });
  }

  // Helper function to display messages in GitHub modal
  function showGithubMessage(msg, type) {
    githubMessage.textContent = msg;
    githubMessage.className = `github-message ${type}`;
  }

  // Close GitHub modal when clicking outside
  githubModal.addEventListener('click', (e) => {
    if (e.target === githubModal) {
      githubModal.classList.add('hidden');
    }
  });
});





// ===== Preview controls: full screen, new tab, reload =====
(function previewControls() {
  const tab = document.getElementById('preview-tab');
  const fullBtn = document.getElementById('previewFullBtn');
  const frame = document.getElementById('preview-frame');
  if (!tab || !fullBtn) return;
  // Full-screen preview: an overlay at <body> level with its own sandboxed frame (a parent card's
  // transform would trap position:fixed, and moving an iframe reloads it), plus the Fullscreen API when allowed.
  let overlay = null;
  function closeFull() {
    if (document.fullscreenElement) document.exitFullscreen().catch(() => {});
    if (overlay) { overlay.remove(); overlay = null; }
    document.body.classList.remove('nf-preview-open');
    fullBtn.textContent = '⤢ Full screen';
  }
  function openFull() {
    if (!window.__nfPreviewDoc) { if (typeof notify === 'function') notify('Generate or load a project first', 'info'); return; }
    overlay = document.createElement('div');
    overlay.className = 'nf-fullpreview';
    overlay.innerHTML = `<div class="nf-fullpreview-bar">
        <div class="device-switch" role="group" aria-label="Preview size">
          <button type="button" class="device-btn active" data-w="100%">${nfIcon('monitor')} Desktop</button>
          <button type="button" class="device-btn" data-w="768px">${nfIcon('tablet')} Tablet</button>
          <button type="button" class="device-btn" data-w="390px">${nfIcon('phone')} Mobile</button>
        </div>
        <span class="preview-note">Full-screen preview · Esc to close</span>
        <button type="button" class="btn btn-sm btn-primary nf-close">✕ Exit full screen</button>
      </div>
      <div class="nf-fullpreview-stage"><iframe sandbox="allow-scripts allow-forms allow-modals" title="Full-screen preview"></iframe></div>`;
    document.body.appendChild(overlay);
    document.body.classList.add('nf-preview-open');
    const f = overlay.querySelector('iframe');
    f.srcdoc = window.__nfPreviewDoc;
    overlay.querySelector('.nf-close').addEventListener('click', closeFull);
    overlay.querySelectorAll('[data-w]').forEach(btn => btn.addEventListener('click', () => {
      overlay.querySelectorAll('[data-w]').forEach(x => x.classList.toggle('active', x === btn));
      f.style.width = btn.dataset.w;
    }));
    fullBtn.textContent = '✕ Exit full screen';
    if (overlay.requestFullscreen) overlay.requestFullscreen().catch(() => {});
  }
  document.addEventListener('fullscreenchange', () => { if (!document.fullscreenElement && overlay) closeFull(); });
  fullBtn.addEventListener('click', () => (overlay ? closeFull() : openFull()));
  document.addEventListener('keydown', e => { if (e.key === 'Escape' && overlay) closeFull(); });
  const reload = document.getElementById('previewReloadBtn');
  if (reload) reload.addEventListener('click', () => { if (window.__nfPreviewDoc && frame) frame.srcdoc = window.__nfPreviewDoc; });
  const newTab = document.getElementById('previewNewTabBtn');
  if (newTab) newTab.addEventListener('click', () => {
    if (!window.__nfPreviewDoc) return;
    const url = URL.createObjectURL(new Blob([window.__nfPreviewDoc], { type: 'text/html' }));
    window.open(url, '_blank', 'noopener');
    setTimeout(() => URL.revokeObjectURL(url), 60000);
  });
})();


// ===== Remember which GitHub repo each project was pushed to (survives reloads) =====
(function pushedRepoMemory() {
  const KEY = 'nova_githubRepos';
  const all = () => { try { return JSON.parse(localStorage.getItem(KEY) || '{}') || {}; } catch (e) { return {}; } };
  window.nfGetPushedInfo = name => (name && all()[name]) || null;
  window.nfGetPushedRepo = name => { const i = window.nfGetPushedInfo(name); return i ? i.repo : ''; };
  window.nfShowPushedRepo = name => {
    const el = document.getElementById('deployStatus') || document.querySelector('.deploy-status');
    const i = window.nfGetPushedInfo(name);
    if (!el) return;
    if (window.nfShowDeploy && window.nfShowDeploy(name)) { window.nfResumeDeploy && window.nfResumeDeploy(name); return; }
    if (!i) { el.textContent = ''; el.className = 'deploy-status'; return; }
    el.innerHTML = '';
    el.append('Pushed to ');
    const a = document.createElement('a');
    a.href = i.repoUrl; a.target = '_blank'; a.rel = 'noopener'; a.textContent = i.repo;
    el.append(a, '. Click Deploy to publish it on Render.');
    el.className = 'deploy-status success';
  };
  window.nfSavePushedRepo = (name, data, quiet) => {
    if (!name || !data || !data.repo) return;
    const m = all();
    m[name] = { repo: data.repo, repoUrl: data.repoUrl || `https://github.com/${data.repo}`, owner: data.owner || data.repo.split('/')[0] };
    try { localStorage.setItem(KEY, JSON.stringify(m)); } catch (e) {}
    window.nfShowPushedRepo(name);
  };
})();


// ===== Remember each project's Render deploy and show the live site (survives reloads) =====
(function deployMemory() {
  const KEY = 'nova_deploys';
  const all = () => { try { return JSON.parse(localStorage.getItem(KEY) || '{}') || {}; } catch (e) { return {}; } };
  window.nfGetDeploy = name => (name && all()[name]) || null;
  window.nfShowDeploy = name => {
    const el = document.getElementById('deployStatus');
    const d = window.nfGetDeploy(name);
    if (!el || !d || !d.serviceId) return false;
    const dash = d.dashboard || `https://dashboard.render.com/web/${d.serviceId}`;
    el.innerHTML = '';
    if (d.status === 'live' && d.url) {
      el.className = 'deploy-status success nf-live';
      el.innerHTML = `<div class="nf-live-row"><span class="nf-live-dot"></span><strong>Live</strong>
          <a class="nf-live-url" target="_blank" rel="noopener"></a></div>
        <div class="nf-live-actions">
          <a class="btn btn-sm btn-primary nf-open" target="_blank" rel="noopener">↗ Open live site</a>
          <button type="button" class="btn btn-sm nf-copy">Copy link</button>
          <a class="btn btn-sm nf-dash" target="_blank" rel="noopener">Render dashboard</a>
        </div>`;
      el.querySelector('.nf-live-url').href = d.url; el.querySelector('.nf-live-url').textContent = d.url;
      el.querySelector('.nf-open').href = d.url; el.querySelector('.nf-dash').href = dash;
      el.querySelector('.nf-copy').addEventListener('click', () => {
        navigator.clipboard && navigator.clipboard.writeText(d.url).then(() => notify('Link copied', 'success'));
      });
      return true;
    }
    if (/failed|canceled|deactivated|suspended/.test(d.status || '')) {
      el.className = 'deploy-status error';
      el.append(`Last deploy: ${d.status}${d.error ? ' (' + d.error + ')' : ''}. `);
    } else {
      el.className = 'deploy-status info';
      el.append(`Render deploy in progress (${d.status || 'started'})… `);
    }
    const a = document.createElement('a');
    a.href = dash; a.target = '_blank'; a.rel = 'noopener'; a.textContent = 'Open Render dashboard';
    el.append(a);
    return true;
  };
  window.nfSaveDeploy = (name, info, quiet) => {
    if (!name || !info) return;
    const m = all();
    m[name] = Object.assign({}, m[name] || {}, Object.fromEntries(Object.entries(info).filter(([, v]) => v != null)));
    try { localStorage.setItem(KEY, JSON.stringify(m)); } catch (e) {}
    const st = m[name].status;
    if (!quiet || st === 'live' || /failed/.test(st || '')) window.nfShowDeploy(name);
  };
})();
