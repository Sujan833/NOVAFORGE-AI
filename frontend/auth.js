/* NovaForge accounts: Firebase Authentication (email + password, Google, password reset, email verification).
 * Loaded before app.js. Exposes window.nfAuth = { ready, getToken(), user, signOut(), openProfile(), requireSignIn() }.
 * When the server has no Firebase config, NovaForge runs without sign-in (single-user, local) and this
 * module only offers a "Set up sign-in" button on this computer. */
(() => {
  const SDK = 'https://www.gstatic.com/firebasejs/13.5.0/';
  const API = (window.location.protocol.startsWith('http') && window.location.port !== '5500')
    ? window.location.origin : 'http://127.0.0.1:5000';
  const nativeFetch = window.fetch.bind(window);
  let fb = null;       // { auth, mod }
  let sawSignedOut = false;
  let resolveReady;
  const state = { enabled: false, user: null, profile: null };
  const nfAuth = window.nfAuth = {
    ready: new Promise(r => { resolveReady = r; }),
    get enabled() { return state.enabled; },
    get user() { return state.user; },
    async getToken(force = false) {
      if (!state.enabled || !fb || !fb.auth.currentUser) return null;
      try { return await fb.auth.currentUser.getIdToken(force); } catch (e) { return null; }
    },
    // Visitors can browse freely; sign-in is asked for when they use something that needs an account.
    requireSignIn(reason) { if (state.enabled && !state.user) showSignIn(reason || 'Sign in to continue. What you typed on this page stays here.', true); },
    // "Sign in with GitHub" for pushing projects: a GitHub token with the repo scope, kept in this tab only.
    get canGithub() { return !!(state.enabled && fb && fb.auth.currentUser); },
    githubAccess: (force = false) => githubAccess(force),
    openProfile: () => openProfile(),
    signOut: () => doSignOut(),
  };

  let ghAccess = null;   // { token, login } for this page only; never stored or sent anywhere but the push call
  async function githubAccess(force) {
    if (ghAccess && !force) return ghAccess;
    if (!fb || !fb.auth.currentUser) throw new Error('Sign in to NovaForge first.');
    const user = fb.auth.currentUser;
    const p = new fb.mod.GithubAuthProvider();
    p.addScope('repo');          // create the repository and push to it
    p.addScope('read:user');
    let result;
    try {
      const linked = user.providerData.some(d => d.providerId === 'github.com');
      result = linked ? await fb.mod.reauthenticateWithPopup(user, p) : await fb.mod.linkWithPopup(user, p);
    } catch (e) {
      const code = (e && e.code) || '';
      if (code === 'auth/credential-already-in-use' || code === 'auth/account-exists-with-different-credential')
        throw new Error('This GitHub account is already used by another NovaForge account. Sign in with that account, or paste a personal access token instead.');
      if (code === 'auth/user-mismatch')
        throw new Error('Pick the GitHub account that is connected to this NovaForge account, or paste a token instead.');
      if (code === 'auth/operation-not-allowed')
        throw new Error('GitHub sign-in is not turned on in Firebase (Authentication > Sign-in method > GitHub). Paste a token instead.');
      throw new Error(friendly(e));
    }
    const cred = fb.mod.GithubAuthProvider.credentialFromResult(result);
    if (!cred || !cred.accessToken) throw new Error('GitHub did not return access. Try again, or paste a token instead.');
    const info = fb.mod.getAdditionalUserInfo(result) || {};
    ghAccess = { token: cred.accessToken, login: info.username || (info.profile && info.profile.login) || '' };
    return ghAccess;
  }

  const esc = v => String(v ?? '').replace(/[&<>"']/g, c => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c]));
  const $ = id => document.getElementById(id);

  function friendly(err) {
    const code = (err && err.code) || '';
    const map = {
      'auth/invalid-credential': 'Wrong email or password.',
      'auth/wrong-password': 'Wrong email or password.',
      'auth/user-not-found': 'No account with this email. Create one instead.',
      'auth/email-already-in-use': 'An account with this email already exists. Sign in instead.',
      'auth/weak-password': 'Use a password of at least 6 characters.',
      'auth/invalid-email': 'That email address looks wrong.',
      'auth/too-many-requests': 'Too many attempts. Wait a minute and try again.',
      'auth/popup-closed-by-user': 'The sign-in window was closed before finishing.',
      'auth/popup-blocked': 'Your browser blocked the sign-in window. Allow pop-ups for this site.',
      'auth/unauthorized-domain': 'This address is not allowed yet. In Firebase: Authentication > Settings > Authorized domains, add ' + location.hostname + '.',
      'auth/operation-not-allowed': 'This sign-in method is off. Enable it in Firebase: Authentication > Sign-in method.',
      'auth/account-exists-with-different-credential': 'This email already has an account with another sign-in method. Sign in with that method (for example Google or email) instead.',
      'auth/network-request-failed': 'Network error. Check your connection.',
      'auth/invalid-api-key': 'The Firebase apiKey is wrong. Re-enter it in sign-in setup.',
      'auth/api-key-not-valid.-please-pass-a-valid-api-key.': 'The Firebase apiKey is wrong. Check FIREBASE_API_KEY in backend/.env.',
    };
    return map[code] || (err && err.message) || 'Something went wrong.';
  }

  // ------------------------------------------------------------ UI scaffolding
  function injectUi() {
    const css = document.createElement('style');
    css.textContent = `
      .nfa-gate{position:fixed;inset:0;z-index:300;display:grid;place-items:center;padding:1rem;background:radial-gradient(700px 420px at 50% -10%,var(--tint-strong),transparent 70%),var(--bg,#09090b)}
      .nfa-close{position:absolute;top:.7rem;right:.7rem;width:30px;height:30px;border-radius:8px;border:1px solid var(--border);background:transparent;color:var(--text-2);font-size:1.2rem;line-height:1;cursor:pointer}.nfa-close:hover{color:var(--text);background:var(--tint)}
      .nfa-gate{background:rgba(0,0,0,.62)!important;backdrop-filter:blur(6px)}
      .nfa-card{position:relative;width:min(400px,100%);background:var(--surface-solid,#111114);border:1px solid var(--border,#222);border-radius:14px;box-shadow:var(--shadow-lg);padding:1.75rem}
      .nfa-brand{display:flex;align-items:center;gap:.6rem;margin-bottom:1.1rem}.nfa-brand b{font-size:1.05rem;font-weight:650;letter-spacing:-.02em}
      .nfa-card h2{margin:.2rem 0 .3rem;font-size:1.4rem;font-weight:600;letter-spacing:-.03em}.nfa-card p.sub{margin:0 0 1.1rem;color:var(--text-2);font-size:.9rem}
      .nfa-field{display:flex;flex-direction:column;gap:.3rem;margin-bottom:.8rem;font-size:.85rem;color:var(--text-2)}
      .nfa-field input{padding:.68rem .8rem;border-radius:8px;border:1px solid var(--border-strong);background:var(--bg);font-family:inherit;color:var(--text);font-size:.95rem}
      .nfa-btn{width:100%;padding:.72rem;border-radius:8px;border:0;font:600 .9rem var(--font);cursor:pointer}
      .nfa-primary{background:var(--primary,#fafafa);color:var(--on-primary,#09090b)}.nfa-primary:hover{opacity:.88}
      .nfa-google{background:transparent;color:var(--text);border:1px solid var(--border-strong);display:flex;align-items:center;justify-content:center;gap:.6rem}
      .nfa-github{background:transparent;color:var(--text);border:1px solid var(--border-strong);display:flex;align-items:center;justify-content:center;gap:.6rem;margin-top:.55rem}
      .nfa-or{display:flex;align-items:center;gap:.6rem;margin:1rem 0;color:var(--text-3,#888);font-size:.8rem}.nfa-or:before,.nfa-or:after{content:"";flex:1;height:1px;background:var(--border)}
      .nfa-links{display:flex;justify-content:space-between;margin-top:.9rem;font-size:.85rem}.nfa-links a{color:var(--text-2);cursor:pointer}.nfa-links a:hover{color:var(--text)}
      .nfa-msg{min-height:1.2em;font-size:.86rem;margin:.2rem 0 .7rem}.nfa-msg.error{color:var(--danger,#f87171)}.nfa-msg.ok{color:var(--success,#34d399)}
      .nfa-avatar{width:34px;height:34px;border-radius:50%;border:2px solid var(--border-strong);background:var(--surface-3);color:var(--text);font-weight:600;display:grid;place-items:center;cursor:pointer;overflow:hidden;padding:0;font-size:.9rem}
      .nfa-avatar img{width:100%;height:100%;object-fit:cover}
      .nfa-prof-head{display:flex;gap:1rem;align-items:center;margin-bottom:1rem}.nfa-prof-head .nfa-avatar{width:64px;height:64px;font-size:1.5rem;cursor:default}
      .nfa-badge{display:inline-block;padding:.15rem .5rem;border-radius:999px;font-size:.75rem;font-weight:700;margin-left:.3rem}
      .nfa-badge.ok{background:rgba(52,211,153,.15);color:var(--success)}.nfa-badge.warn{background:rgba(251,191,36,.15);color:#fbbf24}.nfa-badge.admin{background:var(--tint-strong);color:var(--text)}
      .nfa-stats{display:grid;grid-template-columns:repeat(2,1fr);gap:.6rem;margin:1rem 0}.nfa-stat{background:var(--surface-2);border:1px solid var(--border);border-radius:10px;padding:.7rem}.nfa-stat b{display:block;font-size:1.2rem}.nfa-stat span{font-size:.78rem;color:var(--text-2)}
      .nfa-row{display:flex;gap:.5rem;flex-wrap:wrap;margin-top:.6rem}
      .nfa-db{border:1px solid var(--border);border-radius:12px;padding:.8rem .9rem;margin:0 0 .8rem}.nfa-db-head{display:flex;gap:.4rem;align-items:center;flex-wrap:wrap;font-size:.92rem}
      .nfa-db-help{font-size:.8rem;margin:.4rem 0 .6rem}.nfa-db-form{display:flex;gap:.5rem}.nfa-db-form[hidden]{display:none}
      .nfa-db-form input{flex:1;min-width:0;padding:.6rem .7rem;border-radius:10px;border:1px solid var(--border);background:var(--bg-2);color:var(--text);font-family:monospace;font-size:.8rem}
      .nfa-warnbox{padding:.7rem .85rem;border-radius:10px;background:rgba(251,191,36,.1);border:1px solid rgba(251,191,36,.35);font-size:.86rem;margin-bottom:.8rem}
    `;
    document.head.appendChild(css);
  }

  const GOOGLE_ICON = '<svg width="18" height="18" viewBox="0 0 48 48"><path fill="#EA4335" d="M24 9.5c3.5 0 6.6 1.2 9.1 3.6l6.8-6.8C35.8 2.4 30.3 0 24 0 14.6 0 6.6 5.4 2.6 13.3l7.9 6.1C12.4 13.7 17.7 9.5 24 9.5z"/><path fill="#4285F4" d="M46.5 24.5c0-1.6-.1-3.1-.4-4.5H24v9h12.7c-.6 3-2.3 5.5-4.8 7.2l7.7 6c4.5-4.2 6.9-10.3 6.9-17.7z"/><path fill="#FBBC05" d="M10.5 28.6c-.5-1.4-.8-3-.8-4.6s.3-3.2.8-4.6l-7.9-6.1C1 16.6 0 20.2 0 24s1 7.4 2.6 10.7l7.9-6.1z"/><path fill="#34A853" d="M24 48c6.5 0 11.9-2.1 15.9-5.8l-7.7-6c-2.1 1.4-4.9 2.3-8.2 2.3-6.3 0-11.6-4.2-13.5-9.9l-7.9 6.1C6.6 42.6 14.6 48 24 48z"/></svg>';
  const GITHUB_ICON = '<svg width="18" height="18" viewBox="0 0 16 16" fill="currentColor"><path d="M8 0C3.58 0 0 3.58 0 8c0 3.54 2.29 6.53 5.47 7.59.4.07.55-.17.55-.38 0-.19-.01-.82-.01-1.49-2.01.37-2.53-.49-2.69-.94-.09-.23-.48-.94-.82-1.13-.28-.15-.68-.52-.01-.53.63-.01 1.08.58 1.23.82.72 1.21 1.87.87 2.33.66.07-.52.28-.87.51-1.07-1.78-.2-3.64-.89-3.64-3.95 0-.87.31-1.59.82-2.15-.08-.2-.36-1.02.08-2.12 0 0 .67-.21 2.2.82.64-.18 1.32-.27 2-.27.68 0 1.36.09 2 .27 1.53-1.04 2.2-.82 2.2-.82.44 1.1.16 1.92.08 2.12.51.56.82 1.27.82 2.15 0 3.07-1.87 3.75-3.65 3.95.29.25.54.73.54 1.48 0 1.07-.01 1.93-.01 2.2 0 .21.15.46.55.38A8.013 8.013 0 0016 8c0-4.42-3.58-8-8-8z"/></svg>';
  const LOGO = '<img class="brand-logo" src="./logo.png" alt="" width="34" height="34">';

  // ------------------------------------------------------------ sign-in gate
  let mode = 'signin';
  let gateReason = '';
  function showSignIn(message, isReason) {
    if (isReason) gateReason = message;
    else if (!message) message = gateReason;
    let gate = $('nfaGate');
    if (!gate) {
      gate = document.createElement('div');
      gate.id = 'nfaGate';
      gate.className = 'nfa-gate';
      document.body.appendChild(gate);
    }
    const titles = { signin: ['Welcome back', 'Sign in to your NovaForge workspace.'],
                     signup: ['Create your account', 'Free. Your projects stay private to you.'],
                     reset: ['Reset your password', "We'll email you a link to choose a new password."] };
    const [title, sub] = titles[mode];
    gate.innerHTML = `
      <form class="nfa-card" id="nfaForm" novalidate>
        <button type="button" class="nfa-close" id="nfaClose" aria-label="Close and keep browsing">&times;</button>
        <div class="nfa-brand">${LOGO}<b>NovaForge</b></div>
        <h2>${title}</h2><p class="sub">${sub}</p>
        ${mode !== 'reset' ? `<button type="button" class="nfa-btn nfa-google" id="nfaGoogle">${GOOGLE_ICON} Continue with Google</button>
        <button type="button" class="nfa-btn nfa-github" id="nfaGithub">${GITHUB_ICON} Continue with GitHub</button>
        <div class="nfa-or">or with email</div>` : ''}
        ${mode === 'signup' ? '<label class="nfa-field">Your name<input id="nfaName" autocomplete="name" maxlength="80"></label>' : ''}
        <label class="nfa-field">Email<input id="nfaEmail" type="email" autocomplete="email" required></label>
        ${mode !== 'reset' ? `<label class="nfa-field">Password<input id="nfaPass" type="password" minlength="6" autocomplete="${mode === 'signup' ? 'new-password' : 'current-password'}" required></label>` : ''}
        <div class="nfa-msg" id="nfaMsg"></div>
        <button class="nfa-btn nfa-primary" type="submit" id="nfaSubmit">${mode === 'signin' ? 'Sign in' : mode === 'signup' ? 'Create account' : 'Send reset link'}</button>
        <div class="nfa-links">
          ${mode === 'signin' ? '<a data-mode="reset">Forgot password?</a><a data-mode="signup">Create an account</a>'
            : '<a data-mode="signin">Back to sign in</a>'}
        </div>
      </form>`;
    const msg = (t, cls = 'error') => { const m = $('nfaMsg'); m.textContent = t; m.className = 'nfa-msg ' + cls; };
    if (message) msg(message, 'ok');
    gate.querySelectorAll('[data-mode]').forEach(a => a.addEventListener('click', () => { mode = a.dataset.mode; showSignIn(); }));
    $('nfaClose').addEventListener('click', hideSignIn);
    if (!gate.dataset.esc) {
      gate.dataset.esc = '1';
      document.addEventListener('keydown', e => { if (e.key === 'Escape') hideSignIn(); });
    }
    const g = $('nfaGoogle');
    if (g) g.addEventListener('click', async () => {
      try {
        const p = new fb.mod.GoogleAuthProvider();
        p.setCustomParameters({ prompt: 'select_account' });
        await fb.mod.signInWithPopup(fb.auth, p);
      } catch (e) { msg(friendly(e)); }
    });
    const gh = $('nfaGithub');
    if (gh) gh.addEventListener('click', async () => {
      try {
        const p = new fb.mod.GithubAuthProvider();
        p.addScope('read:user');
        p.addScope('user:email');
        await fb.mod.signInWithPopup(fb.auth, p);
      } catch (e) { msg(friendly(e)); }
    });
    $('nfaForm').addEventListener('submit', async ev => {
      ev.preventDefault();
      const email = $('nfaEmail').value.trim();
      const btn = $('nfaSubmit');
      btn.disabled = true;
      try {
        if (mode === 'reset') {
          await fb.mod.sendPasswordResetEmail(fb.auth, email);
          mode = 'signin';
          showSignIn('Reset link sent. Check your inbox (and spam), then sign in with the new password.');
          return;
        }
        const pass = $('nfaPass').value;
        if (mode === 'signup') {
          const cred = await fb.mod.createUserWithEmailAndPassword(fb.auth, email, pass);
          const name = ($('nfaName').value || '').trim();
          if (name) await fb.mod.updateProfile(cred.user, { displayName: name });
          try { await fb.mod.sendEmailVerification(cred.user); } catch (e) { /* rate limited: can resend from profile */ }
          await cred.user.getIdToken(true);
        } else {
          await fb.mod.signInWithEmailAndPassword(fb.auth, email, pass);
        }
      } catch (e) { msg(friendly(e)); }
      finally { if (btn.isConnected) btn.disabled = false; }
    });
  }

  function hideSignIn() { const g = $('nfaGate'); if (g) g.remove(); gateReason = ''; mode = 'signin'; }

  // ------------------------------------------------------------ topbar avatar + profile
  function initials(u) { return ((u.displayName || u.email || '?').trim()[0] || '?').toUpperCase(); }
  function avatarHtml(u, pic) {
    const src = pic || (u && u.photoURL);
    return src ? `<img src="${esc(src)}" alt="" referrerpolicy="no-referrer">` : esc(initials(u || {}));
  }

  function renderTopbar() {
    const host = document.querySelector('.topbar-actions');
    if (!host) return;
    let btn = $('nfaAvatar');
    let signInBtn = $('nfaSignInBtn');
    if (state.enabled && !state.user) {
      if (btn) btn.remove();
      if (!signInBtn) {
        signInBtn = document.createElement('button');
        signInBtn.id = 'nfaSignInBtn';
        signInBtn.type = 'button';
        signInBtn.className = 'btn btn-sm btn-primary';
        signInBtn.textContent = 'Sign in';
        signInBtn.addEventListener('click', () => { gateReason = ''; showSignIn(); });
        host.appendChild(signInBtn);
      }
      return;
    }
    if (signInBtn) signInBtn.remove();
    if (!state.enabled || !state.user) { if (btn) btn.remove(); return; }
    if (!btn) {
      btn = document.createElement('button');
      btn.id = 'nfaAvatar';
      btn.className = 'nfa-avatar';
      btn.type = 'button';
      btn.addEventListener('click', openProfile);
      host.appendChild(btn);
    }
    btn.title = (state.user.displayName || state.user.email) + ' - profile';
    btn.innerHTML = avatarHtml(state.user, state.profile && state.profile.user.picture);
  }

  function modal(id, title, bodyHtml, footerHtml = '') {
    let m = $(id);
    if (m) m.remove();
    m = document.createElement('div');
    m.id = id;
    m.className = 'modal';
    m.setAttribute('role', 'dialog');
    m.innerHTML = `<div class="modal-content"><div class="modal-header"><h3>${title}</h3>
      <button class="modal-close" type="button" aria-label="Close">&times;</button></div>
      <div class="modal-body">${bodyHtml}</div>${footerHtml ? `<div class="modal-footer">${footerHtml}</div>` : ''}</div>`;
    document.body.appendChild(m);
    const close = () => m.remove();
    m.querySelector('.modal-close').addEventListener('click', close);
    m.addEventListener('click', e => { if (e.target === m) close(); });
    return m;
  }

  async function api(path, opts = {}) {
    const token = await nfAuth.getToken();
    const headers = new Headers(opts.headers || {});
    if (token) headers.set('Authorization', 'Bearer ' + token);
    if (opts.body && !headers.has('Content-Type')) headers.set('Content-Type', 'application/json');
    const res = await nativeFetch(API + path, { ...opts, headers });
    return res.json().catch(() => ({ success: false, error: 'Bad response' }));
  }

  async function loadProfile() {
    const d = await api('/api/me');
    if (d && d.success && d.user) state.profile = d;
    renderTopbar();
    return state.profile;
  }

  async function openProfile() {
    const u = state.user;
    if (!u) return;
    const p = (await loadProfile()) || { user: {}, stats: {} };
    const pu = p.user || {}, st = p.stats || {};
    const providerName = { 'google.com': 'Google', 'github.com': 'GitHub', password: 'Email & password' }[pu.provider || ''] || pu.provider || '-';
    const lim = (used, limit) => `${used ?? 0}${limit ? ' / ' + limit : ''}`;
    const since = pu.created_at ? new Date(pu.created_at).toLocaleDateString() : '-';
    const isPassword = (u.providerData || []).some(x => x.providerId === 'password');
    const m = modal('nfaProfile', 'Your profile', `
      ${!u.emailVerified && isPassword ? `<div class="nfa-warnbox">Please verify <b>${esc(u.email)}</b>: open the link we emailed you. Builds unlock once it's verified.
        <div class="nfa-row"><button class="btn btn-secondary" id="nfaResend" type="button">Resend email</button>
        <button class="btn btn-secondary" id="nfaVerified" type="button">I've verified</button></div></div>` : ''}
      <div class="nfa-prof-head"><div class="nfa-avatar">${avatarHtml(u, pu.picture)}</div>
        <div><div style="font-weight:800;font-size:1.1rem">${esc(pu.name || u.displayName || 'No name yet')}
          ${pu.role === 'admin' ? '<span class="nfa-badge admin">Admin</span>' : ''}</div>
          <div class="muted">${esc(u.email)} ${u.emailVerified ? '<span class="nfa-badge ok">Verified</span>' : '<span class="nfa-badge warn">Not verified</span>'}</div>
          <div class="muted" style="font-size:.82rem">Signed in with ${esc(providerName)} · member since ${esc(since)}</div></div></div>
      <label class="nfa-field">Display name<input id="nfaProfName" maxlength="80" value="${esc(pu.name || u.displayName || '')}"></label>
      <div class="nfa-stats">
        <div class="nfa-stat"><b>${st.projects ?? 0}</b><span>Your projects</span></div>
        <div class="nfa-stat"><b>${st.liveSites ?? 0}</b><span>Live sites</span></div>
        <div class="nfa-stat"><b>${lim(st.buildsToday, st.buildLimit)}</b><span>Builds today${st.buildLimit ? '' : ' (no limit)'}</span></div>
        <div class="nfa-stat"><b>${lim(st.copilotToday, st.copilotLimit)}</b><span>Copilot edits today${st.copilotLimit ? '' : ' (no limit)'}</span></div>
      </div>
      <div class="nfa-db" id="nfaDb"><div class="nfa-db-head">${window.nfIcon ? nfIcon('database') : ''} <b>My database</b> <span class="muted" id="nfaDbState">checking…</span></div>
        <p class="muted nfa-db-help">Your deployed sites save their customers, orders and messages here. Create a free database at
          <a href="https://neon.tech" target="_blank" rel="noopener">neon.tech</a>, copy its connection string and paste it below.
          It is tested, stored encrypted and only given to your own sites; it never goes into your code or GitHub.</p>
        <div class="nfa-db-form" id="nfaDbForm"><input id="nfaDbUrl" type="password" autocomplete="off" spellcheck="false" placeholder="postgresql://user:password@ep-xxxx.neon.tech/neondb">
          <button class="btn btn-secondary" id="nfaDbSave" type="button">Save &amp; test</button></div>
        <button class="link-btn" id="nfaDbRemove" type="button" hidden>Disconnect this database</button></div>
      <div class="nfa-msg" id="nfaProfMsg"></div>`,
      `${isPassword ? '<button class="btn btn-secondary" id="nfaChangePass" type="button">Change password</button>' : ''}
       <span class="spacer"></span>
       <button class="btn btn-secondary" id="nfaSignOut" type="button">Sign out</button>
       <button class="btn btn-primary" id="nfaSaveProf" type="button">Save</button>`);
    const msg = (t, cls = 'ok') => { const el = $('nfaProfMsg'); el.textContent = t; el.className = 'nfa-msg ' + cls; };
    m.querySelector('#nfaSignOut').addEventListener('click', doSignOut);
    // My database: the user's own PostgreSQL (e.g. Neon) for the sites they deploy
    const dbState = (d) => {
      const st = $('nfaDbState'), rm = $('nfaDbRemove'), form = $('nfaDbForm');
      if (!st) return;
      if (!d || !d.success) { st.textContent = 'unavailable'; return; }
      if (!d.available) { st.textContent = 'not set up on this server (admin: add NOVAFORGE_SECRET_KEY)'; form.hidden = true; return; }
      st.innerHTML = d.connected ? `<span class="nfa-badge ok">Connected</span> ${esc(d.host)} / ${esc(d.database)}` : 'not connected · site data resets when Render restarts';
      rm.hidden = !d.connected;
      $('nfaDbUrl').placeholder = d.connected ? 'Paste a new link to replace it' : 'postgresql://user:password@ep-xxxx.neon.tech/neondb';
    };
    api('/api/me/database').then(dbState).catch(() => dbState(null));
    m.querySelector('#nfaDbSave').addEventListener('click', async () => {
      const url = $('nfaDbUrl').value.trim();
      if (!url) { msg('Paste your database connection string first.', 'error'); return; }
      const b = $('nfaDbSave'); b.disabled = true; msg('Testing the connection…', 'ok');
      try {
        const d = await api('/api/me/database', { method: 'PUT', body: JSON.stringify({ url }) });
        if (!d.success) throw new Error(d.error);
        $('nfaDbUrl').value = '';
        dbState(Object.assign({ available: true }, d));
        msg(`Connected (PostgreSQL ${d.version}). Deploy or redeploy a site to start saving its data there.`);
      } catch (e) { msg(e.message || String(e), 'error'); } finally { b.disabled = false; }
    });
    m.querySelector('#nfaDbRemove').addEventListener('click', async () => {
      if (!confirm('Disconnect this database? Sites you deploy after this go back to temporary storage. Data already in the database stays there.')) return;
      const d = await api('/api/me/database', { method: 'DELETE' });
      dbState(Object.assign({ success: true, available: true }, d));
      msg('Disconnected.');
    });
    m.querySelector('#nfaSaveProf').addEventListener('click', async () => {
      const name = $('nfaProfName').value.trim();
      try {
        await fb.mod.updateProfile(fb.auth.currentUser, { displayName: name });
        const d = await api('/api/me', { method: 'PUT', body: JSON.stringify({ name }) });
        if (!d.success) throw new Error(d.error);
        state.profile = d;
        renderTopbar();
        msg('Saved.');
      } catch (e) { msg(friendly(e), 'error'); }
    });
    const cp = m.querySelector('#nfaChangePass');
    if (cp) cp.addEventListener('click', async () => {
      try { await fb.mod.sendPasswordResetEmail(fb.auth, u.email); msg('We emailed you a link to set a new password.'); }
      catch (e) { msg(friendly(e), 'error'); }
    });
    const rs = m.querySelector('#nfaResend');
    if (rs) rs.addEventListener('click', async () => {
      try { await fb.mod.sendEmailVerification(fb.auth.currentUser); msg('Verification email sent.'); }
      catch (e) { msg(friendly(e), 'error'); }
    });
    const vf = m.querySelector('#nfaVerified');
    if (vf) vf.addEventListener('click', async () => {
      await fb.auth.currentUser.reload();
      await fb.auth.currentUser.getIdToken(true);
      state.user = fb.auth.currentUser;
      if (state.user.emailVerified) { msg('Thanks, your email is verified.'); setTimeout(openProfile, 600); }
      else msg("Not verified yet. Open the link in the email first (check spam).", 'error');
    });
  }

  async function doSignOut() {
    try {
      // the next person on this browser must not see this user's saved deploys / repos / last project
      Object.keys(localStorage).filter(k => k.startsWith('nova_')).forEach(k => localStorage.removeItem(k));
      Object.keys(sessionStorage).filter(k => k.startsWith('nova_')).forEach(k => sessionStorage.removeItem(k));
      await fb.mod.signOut(fb.auth);
    } finally { location.reload(); }
  }

  // ------------------------------------------------------------ one-time setup (this computer only)
  function offerSetup() {
    const host = document.querySelector('.topbar-actions');
    if (!host || $('nfaSetupBtn')) return;
    const b = document.createElement('button');
    b.id = 'nfaSetupBtn';
    b.type = 'button';
    b.className = 'btn btn-secondary';
    b.innerHTML = (window.nfIcon ? nfIcon('user') + ' ' : '') + 'Set up sign-in';
    b.title = 'Add accounts (email, Google) with free Firebase Authentication';
    b.addEventListener('click', openSetup);
    host.insertBefore(b, host.firstChild);
  }

  function openSetup() {
    const m = modal('nfaSetup', 'Set up sign-in (Firebase, free)', `
      <p class="muted" style="margin-top:0">In <a href="https://console.firebase.google.com" target="_blank" rel="noopener">Firebase console</a>:
      create a project, enable <b>Authentication → Email/Password</b> and <b>Google</b>, then
      <b>Project settings → Your apps → Web (&lt;/&gt;)</b> and copy these values. They are public by design.</p>
      <label class="nfa-field">apiKey<input id="nfsApiKey" class="mono" placeholder="AIza..."></label>
      <label class="nfa-field">authDomain<input id="nfsDomain" class="mono" placeholder="your-project.firebaseapp.com"></label>
      <label class="nfa-field">projectId<input id="nfsProject" class="mono" placeholder="your-project"></label>
      <label class="nfa-field">appId<input id="nfsApp" class="mono" placeholder="1:123:web:abc"></label>
      <label class="nfa-field">Admin email (your account)<input id="nfsAdmin" type="email" placeholder="you@example.com"></label>
      <p class="muted" style="font-size:.82rem">Tip: paste the whole <code>firebaseConfig = {...}</code> block into apiKey and the fields fill themselves.</p>
      <div class="nfa-msg" id="nfsMsg"></div>`,
      '<span class="spacer"></span><button class="btn btn-primary" id="nfsSave" type="button">Turn on sign-in</button>');
    $('nfsApiKey').addEventListener('paste', e => {
      const t = (e.clipboardData || window.clipboardData).getData('text');
      const pick = k => (t.match(new RegExp(k + '\\s*:\\s*["\']([^"\']+)')) || [])[1];
      if (pick('apiKey')) {
        e.preventDefault();
        $('nfsApiKey').value = pick('apiKey') || '';
        $('nfsDomain').value = pick('authDomain') || '';
        $('nfsProject').value = pick('projectId') || '';
        $('nfsApp').value = pick('appId') || '';
      }
    });
    m.querySelector('#nfsSave').addEventListener('click', async () => {
      const body = { apiKey: $('nfsApiKey').value.trim(), authDomain: $('nfsDomain').value.trim(),
                     projectId: $('nfsProject').value.trim(), appId: $('nfsApp').value.trim(),
                     adminEmail: $('nfsAdmin').value.trim() };
      const d = await api('/api/auth/config', { method: 'POST', body: JSON.stringify(body) });
      const el = $('nfsMsg');
      if (!d.success) { el.textContent = d.error || 'Could not save'; el.className = 'nfa-msg error'; return; }
      el.textContent = 'Sign-in is on. Reloading...';
      el.className = 'nfa-msg ok';
      setTimeout(() => location.reload(), 800);
    });
  }

  // ------------------------------------------------------------ boot
  async function boot() {
    injectUi();
    let cfg;
    try {
      cfg = await nativeFetch(API + '/api/auth/config').then(r => r.json());
    } catch (e) {
      resolveReady(null);
      return;
    }
    if (!cfg || !cfg.enabled) {
      if (cfg && cfg.canSetup) offerSetup();
      resolveReady(null);
      return;
    }
    state.enabled = true;
    try {
      const [appMod, authMod] = await Promise.all([import(SDK + 'firebase-app.js'), import(SDK + 'firebase-auth.js')]);
      const app = appMod.initializeApp(cfg.config);
      const auth = authMod.getAuth(app);
      fb = { auth, mod: authMod };
    } catch (e) {
      document.body.insertAdjacentHTML('beforeend', '<div class="nfa-gate"><div class="nfa-card"><h2>Sign-in is unavailable</h2><p class="sub">Could not load Firebase. Check your internet connection and reload.</p></div></div>');
      return;
    }
    fb.mod.onAuthStateChanged(fb.auth, async user => {
      state.user = user;
      if (!user) {                       // signed out: the site stays open to browse
        state.profile = null;
        renderTopbar();
        sawSignedOut = true;
        resolveReady(null);
        return;
      }
      hideSignIn();
      renderTopbar();
      await loadProfile();
      resolveReady(user);
      if (sawSignedOut) window.dispatchEvent(new CustomEvent('nf-signed-in'));
    });
  }

  if (document.readyState === 'loading') document.addEventListener('DOMContentLoaded', boot);
  else boot();
})();
